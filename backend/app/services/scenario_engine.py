"""BizLens What-If Scenario Simulation Engine.

Implements deterministic multi-driver scenario modeling with transparent elasticity assumptions,
financial variance waterfall breakdowns, price/cost sensitivity matrices, and guardrailed
executive trade-off narrations.
Strictly adheres to RULES.md: all calculations run deterministically in DuckDB / Python,
with GenAI providing guardrailed trade-off explanations.
"""

import time
import math
import hashlib
import re
from typing import Dict, Any, List, Optional, Tuple
from pathlib import Path
import duckdb
from sqlalchemy.orm import Session

from app.core.logging import logger
from app.core.errors import NotFoundError
from app.db.models import Dataset, DatasetVersion, ColumnMapping, Scenario, UserSetting
from app.services.analytics_engine import format_metric_value
from app.services.gemini_client import gemini_client
from app.services.guardrails import guardrail
from app.schemas.scenarios import (
    DriverAdjustment,
    ElasticityAssumptions,
    ScenarioMetrics,
    WaterfallStep,
    SensitivityCell,
    ScenarioSimulationResponse,
    ScenarioRecordResponse,
    ScenarioCompareResponse,
)


def _format_currency_inr(value: float) -> str:
    abs_v = abs(value)
    sign = "-" if value < 0 else ""
    if abs_v >= 10_000_000:
        return f"{sign}₹{abs_v / 10_000_000:.2f} Cr"
    elif abs_v >= 100_000:
        return f"{sign}₹{abs_v / 100_000:.2f} L"
    else:
        return f"{sign}₹{abs_v:,.2f}"


def _format_units(value: int, unit: str = "units") -> str:
    abs_v = abs(int(round(value)))
    sign = "-" if value < 0 else ""
    if abs_v >= 10_000_000:
        return f"{sign}{abs_v / 10_000_000:.2f} Cr {unit}"
    elif abs_v >= 100_000:
        return f"{sign}{abs_v / 100_000:.2f} L {unit}"
    else:
        return f"{sign}{abs_v:,} {unit}"


DEFAULT_MARKETING_ELASTICITY = 0.25
DEFAULT_PRICE_ELASTICITY = -0.80
DEFAULT_VARIABLE_COST_RATIO = 0.65
METHODOLOGY_NOTE = (
    "Volume response: Delta Q = Q0 * epsilon * (Delta P / P0). Variable COGS scales with simulated volume; "
    "fixed operating costs stay the same. Baseline revenue, cost and volume are summed from your dataset."
)


def _q(col: str) -> str:
    return '"' + col.replace('"', '""') + '"'


class ScenarioEngine:
    """Deterministic microeconomic scenario simulation and sensitivity analysis engine."""

    def get_baseline_facts(
        self,
        db: Session,
        dataset_id: str,
    ) -> Tuple[DatasetVersion, Dict[str, Any], ElasticityAssumptions]:
        """Calculates the baseline (revenue, cost, volume) from the dataset's own Parquet file.

        Nothing is invented: if the dataset has no revenue column or no cost/profit column the
        what-if panel cannot run, and a DatasetUnsuitableError explains what is missing.
        """
        from app.services.dataset_suitability import DatasetUnsuitableError

        dataset = db.query(Dataset).filter(Dataset.id == dataset_id, Dataset.deleted_at.is_(None)).first()
        if not dataset:
            raise NotFoundError(f"Dataset '{dataset_id}' not found.")

        version = (
            db.query(DatasetVersion).filter(DatasetVersion.id == dataset.active_version_id).first()
            if dataset.active_version_id
            else None
        )
        if not version:
            raise NotFoundError(f"Dataset '{dataset.name}' has no active version.")

        parquet_path = version.resolved_parquet_path
        if not parquet_path.exists():
            raise NotFoundError(f"Data file for dataset '{dataset.name}' is missing on disk.")

        mapping_record = db.query(ColumnMapping).filter(ColumnMapping.version_id == version.id).first()
        column_roles: Dict[str, str] = {}
        if mapping_record and mapping_record.mapping:
            for col_name, item in mapping_record.mapping.items():
                if isinstance(item, dict) and item.get("role") and item["role"] not in column_roles:
                    column_roles[item["role"]] = col_name

        sales_col = column_roles.get("revenue") or column_roles.get("sales")
        quantity_col = column_roles.get("quantity")
        cost_col = column_roles.get("cost")
        profit_col = column_roles.get("profit")

        if not sales_col:
            raise DatasetUnsuitableError(
                "What-If Analysis needs a sales / revenue column, and this dataset doesn't have one.",
                capability="what_if",
            )
        if not cost_col and not profit_col:
            raise DatasetUnsuitableError(
                "What-If Analysis needs a cost or profit column to work out margins, and this dataset doesn't have one.",
                capability="what_if",
            )

        con = duckdb.connect()
        try:
            p_str = str(parquet_path).replace("\\", "/").replace("'", "''")
            con.execute(f"CREATE VIEW t AS SELECT * FROM read_parquet('{p_str}')")

            rev_expr = f"SUM(TRY_CAST({_q(sales_col)} AS DOUBLE))"
            qty_expr = f"SUM(TRY_CAST({_q(quantity_col)} AS DOUBLE))" if quantity_col else "COUNT(*)"
            if cost_col:
                cost_expr = f"SUM(TRY_CAST({_q(cost_col)} AS DOUBLE))"
            else:
                cost_expr = f"{rev_expr} - SUM(TRY_CAST({_q(profit_col)} AS DOUBLE))"

            row = con.execute(f"SELECT {rev_expr}, {qty_expr}, {cost_expr} FROM t").fetchone()
            base_rev = float(row[0]) if row and row[0] is not None else 0.0
            base_qty = float(row[1]) if row and row[1] is not None else 0.0
            base_cogs = float(row[2]) if row and row[2] is not None else 0.0

            if base_rev <= 0 or base_qty <= 0:
                raise DatasetUnsuitableError(
                    "What-If Analysis needs positive sales and volume totals, but this dataset's totals are zero or negative.",
                    capability="what_if",
                )

            # Price elasticity cannot be measured reliably from transaction totals alone
            # (dividing revenue by quantity creates a false price-volume link), so it stays
            # an explicit, adjustable assumption instead of a number presented as "calibrated".
            elasticity = DEFAULT_PRICE_ELASTICITY
            elasticity_source = "default assumption (-0.80), adjust it to match your market"
        finally:
            con.close()

        base_gp = base_rev - base_cogs
        baseline_facts = {
            "revenue": base_rev,
            "volume_units": int(round(base_qty)),
            "volume_is_orders": not bool(quantity_col),
            "cogs": base_cogs,
            "gross_profit": base_gp,
            "gross_margin_pct": round(base_gp / base_rev * 100.0, 2),
            "avg_unit_price": round(base_rev / base_qty, 2),
            "avg_unit_cost": round(base_cogs / base_qty, 2),
        }

        cost_basis = f"cost from '{cost_col}'" if cost_col else f"cost = revenue - '{profit_col}'"
        volume_basis = f"volume from '{quantity_col}'" if quantity_col else "volume = number of transactions (no quantity column)"
        assumptions = ElasticityAssumptions(
            price_elasticity=elasticity,
            marketing_elasticity=DEFAULT_MARKETING_ELASTICITY,
            variable_cost_ratio=DEFAULT_VARIABLE_COST_RATIO,
            fixed_cost_ratio=round(1 - DEFAULT_VARIABLE_COST_RATIO, 2),
            source=(
                f"Baseline from your data: revenue from '{sales_col}', {cost_basis}, {volume_basis}. "
                f"Price elasticity: {elasticity_source}. Marketing elasticity and the variable/fixed cost split "
                f"are default assumptions you can change."
            ),
            methodology_note=METHODOLOGY_NOTE,
        )
        return version, baseline_facts, assumptions

    def simulate(
        self,
        db: Session,
        request_dataset_id: str,
        drivers: DriverAdjustment,
        custom_assumptions: Optional[ElasticityAssumptions] = None,
    ) -> ScenarioSimulationResponse:
        """Executes deterministic scenario simulation and builds variance waterfall and sensitivity matrix."""
        t0 = time.perf_counter()

        version, base, default_assumptions = self.get_baseline_facts(db, request_dataset_id)
        assumptions = custom_assumptions or default_assumptions

        # Baseline metrics object
        baseline_metrics = ScenarioMetrics(
            revenue=base["revenue"],
            revenue_formatted=_format_currency_inr(base["revenue"]),
            volume_units=base["volume_units"],
            volume_formatted=_format_units(base["volume_units"], "orders" if base.get("volume_is_orders") else "units"),
            cogs=base["cogs"],
            cogs_formatted=_format_currency_inr(base["cogs"]),
            gross_profit=base["gross_profit"],
            gross_profit_formatted=_format_currency_inr(base["gross_profit"]),
            gross_margin_pct=base["gross_margin_pct"],
            avg_unit_price=base["avg_unit_price"],
            avg_unit_cost=base["avg_unit_cost"],
        )

        # Simulation mechanics
        p_pct = drivers.price_pct / 100.0
        c_pct = drivers.cost_pct / 100.0
        m_pct = drivers.marketing_spend_pct / 100.0
        d_pct = drivers.discount_pct / 100.0

        # Effective price realization
        p0 = base["avg_unit_price"]
        p1 = max(0.01, p0 * (1.0 + p_pct) * (1.0 - d_pct))

        # Effective unit cost
        c0 = base["avg_unit_cost"]
        c1 = max(0.01, c0 * (1.0 + c_pct))

        # Volume response using transparent microeconomic elasticity
        q0 = base["volume_units"]
        vol_change_price = q0 * assumptions.price_elasticity * p_pct
        vol_change_mktg = q0 * assumptions.marketing_elasticity * m_pct
        net_vol_change = vol_change_price + vol_change_mktg
        q1 = max(0, int(round(q0 + net_vol_change)))

        # Simulated financials
        r1 = p1 * q1
        var_ratio = assumptions.variable_cost_ratio
        fix_ratio = assumptions.fixed_cost_ratio

        # Variable COGS scales with simulated volume; fixed cost holds invariant
        k1 = (q1 * c1 * var_ratio) + (q0 * c0 * fix_ratio)
        gp1 = r1 - k1
        margin1 = (gp1 / r1 * 100.0) if r1 > 0 else 0.0

        simulated_metrics = ScenarioMetrics(
            revenue=round(r1, 2),
            revenue_formatted=_format_currency_inr(r1),
            volume_units=q1,
            volume_formatted=_format_units(q1, "orders" if base.get("volume_is_orders") else "units"),
            cogs=round(k1, 2),
            cogs_formatted=_format_currency_inr(k1),
            gross_profit=round(gp1, 2),
            gross_profit_formatted=_format_currency_inr(gp1),
            gross_margin_pct=round(margin1, 2),
            avg_unit_price=round(p1, 2),
            avg_unit_cost=round(c1, 2),
        )

        # Compute key deltas
        rev_delta_abs = r1 - base["revenue"]
        rev_delta_pct = (rev_delta_abs / base["revenue"] * 100.0) if base["revenue"] > 0 else 0.0
        gp_delta_abs = gp1 - base["gross_profit"]
        gp_delta_pct = (gp_delta_abs / base["gross_profit"] * 100.0) if base["gross_profit"] > 0 else 0.0
        vol_delta_abs = q1 - q0
        vol_delta_pct = (vol_delta_abs / q0 * 100.0) if q0 > 0 else 0.0
        margin_delta_pts = margin1 - base["gross_margin_pct"]

        deltas = {
            "revenue_delta_abs": round(rev_delta_abs, 2),
            "revenue_delta_formatted": _format_currency_inr(rev_delta_abs),
            "revenue_delta_pct": round(rev_delta_pct, 2),
            "profit_delta_abs": round(gp_delta_abs, 2),
            "profit_delta_formatted": _format_currency_inr(gp_delta_abs),
            "profit_delta_pct": round(gp_delta_pct, 2),
            "volume_delta_abs": vol_delta_abs,
            "volume_delta_formatted": _format_units(vol_delta_abs, "orders" if base.get("volume_is_orders") else "units"),
            "volume_delta_pct": round(vol_delta_pct, 2),
            "margin_delta_pts": round(margin_delta_pts, 2),
        }

        # Build Variance Waterfall Steps
        waterfall = self._build_waterfall(base, p0, p1, q0, q1, c0, c1, var_ratio, fix_ratio, gp1)

        # Build Sensitivity Matrix
        sensitivity_matrix = self._build_sensitivity_matrix(base, assumptions)

        # Pre-computed facts dictionary for guardrails
        facts_dict = {
            "dataset_id": request_dataset_id,
            "price_pct": drivers.price_pct,
            "cost_pct": drivers.cost_pct,
            "marketing_spend_pct": drivers.marketing_spend_pct,
            "discount_pct": drivers.discount_pct,
            "base_revenue": base["revenue"],
            "sim_revenue": r1,
            "base_profit": base["gross_profit"],
            "sim_profit": gp1,
            "profit_delta_pct": round(gp_delta_pct, 2),
            "base_volume": q0,
            "sim_volume": q1,
            "volume_delta_pct": round(vol_delta_pct, 2),
            "margin_delta_pts": round(margin_delta_pts, 2),
            "price_elasticity": assumptions.price_elasticity,
        }

        # Strategic summary with GenAI or certified deterministic template
        strategic_summary = self._generate_strategic_summary(db, facts_dict, simulated_metrics, deltas, assumptions)

        fact_badges = [
            {"label": "Simulated Revenue", "value": simulated_metrics.revenue_formatted, "verified": True},
            {"label": "Profit Delta", "value": f"{deltas['profit_delta_pct']:+.1f}%", "verified": True},
            {"label": "Volume Impact", "value": f"{deltas['volume_delta_pct']:+.1f}%", "verified": True},
            {"label": "Margin Shift", "value": f"{deltas['margin_delta_pts']:+.2f} pts", "verified": True},
            {"label": "Demand Elasticity", "value": f"ε = {assumptions.price_elasticity:.2f}", "verified": True},
        ]

        lineage_ref = {
            "dataset_id": request_dataset_id,
            "version_id": version.id,
            "content_hash": version.content_hash,
            "engine": "DuckDB Microeconomic Scenario Engine",
            "formula_registry_version": "v1.0",
            "fixed_cost_ratio": assumptions.fixed_cost_ratio,
            "variable_cost_ratio": assumptions.variable_cost_ratio,
        }

        exec_time = (time.perf_counter() - t0) * 1000

        return ScenarioSimulationResponse(
            dataset_id=request_dataset_id,
            baseline_metrics=baseline_metrics,
            simulated_metrics=simulated_metrics,
            deltas=deltas,
            assumptions=assumptions,
            waterfall=waterfall,
            sensitivity_matrix=sensitivity_matrix,
            strategic_summary=strategic_summary,
            fact_badges=fact_badges,
            lineage_ref=lineage_ref,
            execution_time_ms=round(exec_time, 2),
        )

    def _build_waterfall(
        self,
        base: Dict[str, Any],
        p0: float,
        p1: float,
        q0: int,
        q1: int,
        c0: float,
        c1: float,
        var_ratio: float,
        fix_ratio: float,
        gp1: float,
    ) -> List[WaterfallStep]:
        """Builds mathematically balanced gross profit variance waterfall steps."""
        g0 = base["gross_profit"]

        # 1. Price Effect: Price difference on base volume
        price_effect = (p1 - p0) * q0

        # 2. Volume Effect: Volume difference at base unit margin
        base_unit_margin = p0 - (c0 * var_ratio)
        volume_effect = (q1 - q0) * base_unit_margin

        # 3. Cost Effect: Impact of cost inflation on variable units
        cost_effect = -((c1 - c0) * q1 * var_ratio)

        # 4. Residual Interaction (cross elasticity / secondary adjustments)
        reconciled_sum = g0 + price_effect + volume_effect + cost_effect
        interaction_residual = gp1 - reconciled_sum

        steps: List[WaterfallStep] = []

        # Baseline
        running = g0
        steps.append(
            WaterfallStep(
                label="Baseline Gross Profit",
                delta_value=g0,
                delta_formatted=_format_currency_inr(g0),
                running_total=running,
                running_formatted=_format_currency_inr(running),
                step_type="baseline",
            )
        )

        # Price Realization Effect
        running += price_effect
        steps.append(
            WaterfallStep(
                label="Price Realization Effect",
                delta_value=price_effect,
                delta_formatted=_format_currency_inr(price_effect),
                running_total=running,
                running_formatted=_format_currency_inr(running),
                step_type="positive" if price_effect >= 0 else "negative",
            )
        )

        # Volume Response Effect
        running += volume_effect
        steps.append(
            WaterfallStep(
                label="Volume Elasticity Effect",
                delta_value=volume_effect,
                delta_formatted=_format_currency_inr(volume_effect),
                running_total=running,
                running_formatted=_format_currency_inr(running),
                step_type="positive" if volume_effect >= 0 else "negative",
            )
        )

        # Cost Inflation Effect
        if abs(cost_effect) > 1.0:
            running += cost_effect
            steps.append(
                WaterfallStep(
                    label="COGS Inflation Effect",
                    delta_value=cost_effect,
                    delta_formatted=_format_currency_inr(cost_effect),
                    running_total=running,
                    running_formatted=_format_currency_inr(running),
                    step_type="positive" if cost_effect >= 0 else "negative",
                )
            )

        # Interaction / Residual
        if abs(interaction_residual) > 1.0:
            running += interaction_residual
            steps.append(
                WaterfallStep(
                    label="Volume/Price Interaction",
                    delta_value=interaction_residual,
                    delta_formatted=_format_currency_inr(interaction_residual),
                    running_total=running,
                    running_formatted=_format_currency_inr(running),
                    step_type="positive" if interaction_residual >= 0 else "negative",
                )
            )

        # Simulated Result
        steps.append(
            WaterfallStep(
                label="Simulated Gross Profit",
                delta_value=gp1,
                delta_formatted=_format_currency_inr(gp1),
                running_total=gp1,
                running_formatted=_format_currency_inr(gp1),
                step_type="result",
            )
        )

        return steps

    def _build_sensitivity_matrix(
        self,
        base: Dict[str, Any],
        assumptions: ElasticityAssumptions,
    ) -> List[List[SensitivityCell]]:
        """Generates a 5x5 price vs cost sensitivity grid."""
        price_steps = [-10.0, -5.0, 0.0, 5.0, 10.0]
        cost_steps = [-5.0, 0.0, 5.0, 10.0, 15.0]

        p0 = base["avg_unit_price"]
        c0 = base["avg_unit_cost"]
        q0 = base["volume_units"]
        g0 = base["gross_profit"]
        var_ratio = assumptions.variable_cost_ratio
        fix_ratio = assumptions.fixed_cost_ratio

        matrix: List[List[SensitivityCell]] = []

        for p_pct in price_steps:
            row: List[SensitivityCell] = []
            for c_pct in cost_steps:
                p1 = max(0.01, p0 * (1.0 + p_pct / 100.0))
                c1 = max(0.01, c0 * (1.0 + c_pct / 100.0))

                # Volume response
                d_q = q0 * assumptions.price_elasticity * (p_pct / 100.0)
                q1 = max(0, int(round(q0 + d_q)))

                # Financials
                r1 = p1 * q1
                k1 = (q1 * c1 * var_ratio) + (q0 * c0 * fix_ratio)
                gp1 = r1 - k1
                delta_pct = ((gp1 - g0) / g0 * 100.0) if g0 > 0 else 0.0

                is_base = (p_pct == 0.0 and c_pct == 0.0)
                row.append(
                    SensitivityCell(
                        price_delta_pct=p_pct,
                        cost_delta_pct=c_pct,
                        simulated_profit=round(gp1, 2),
                        profit_formatted=_format_currency_inr(gp1),
                        profit_delta_pct=round(delta_pct, 1),
                        is_baseline=is_base,
                    )
                )
            matrix.append(row)

        return matrix

    def _generate_strategic_summary(
        self,
        db: Session,
        facts: Dict[str, Any],
        metrics: ScenarioMetrics,
        deltas: Dict[str, Any],
        assumptions: ElasticityAssumptions,
    ) -> str:
        """Produces guarded AI trade-off summary with certified fallback template."""
        # 1. Deterministic certified template fallback
        price_adj = facts["price_pct"]
        cost_adj = facts["cost_pct"]
        p_sign = "+" if price_adj >= 0 else ""
        c_sign = "+" if cost_adj >= 0 else ""
        delta_p_sign = "+" if deltas["profit_delta_pct"] >= 0 else ""
        vol_sign = "+" if deltas["volume_delta_pct"] >= 0 else ""
        margin_sign = "+" if deltas["margin_delta_pts"] >= 0 else ""

        fallback_summary = (
            f"Simulating a {p_sign}{price_adj:.1f}% price adjustment with {c_sign}{cost_adj:.1f}% cost inflation "
            f"projects Net Revenue of {metrics.revenue_formatted} and Gross Profit of {metrics.gross_profit_formatted} "
            f"({delta_p_sign}{deltas['profit_delta_pct']:.1f}% change). "
            f"Unit volume responds with {vol_sign}{deltas['volume_delta_pct']:.1f}% contraction to {metrics.volume_formatted} "
            f"under transparent demand elasticity (ε = {assumptions.price_elasticity:.2f}), driving a net gross margin shift of "
            f"{margin_sign}{deltas['margin_delta_pts']:.2f} percentage points."
        )

        if not gemini_client.is_available:
            return fallback_summary

        prompt = f"""
You are BizLens executive decision engine explaining a what-if financial scenario simulation.
RULES:
1. ONLY reference numbers provided in the calculated facts.
2. NEVER invent or hallucinate dataset numbers or projections.
3. Highlight the core economic trade-off: price realization vs volume elasticity vs net profit.
4. Keep the summary to exactly 2-3 concise, professional executive sentences.

CALCULATED FACTS:
- Price Adjustment: {price_adj:+.1f}%
- Cost Adjustment: {cost_adj:+.1f}%
- Baseline Revenue: {_format_currency_inr(facts['base_revenue'])}
- Simulated Revenue: {metrics.revenue_formatted}
- Baseline Gross Profit: {_format_currency_inr(facts['base_profit'])}
- Simulated Gross Profit: {metrics.gross_profit_formatted} ({delta_p_sign}{deltas['profit_delta_pct']:.1f}%)
- Unit Volume Delta: {deltas['volume_delta_formatted']} ({vol_sign}{deltas['volume_delta_pct']:.1f}%)
- Net Gross Margin Shift: {margin_sign}{deltas['margin_delta_pts']:.2f} percentage points
- Price Elasticity: ε = {assumptions.price_elasticity:.2f}
"""
        fact_values: List[float] = []
        for v in list(facts.values()) + list(deltas.values()):
            try:
                fact_values.append(float(v))
            except (ValueError, TypeError):
                pass

        # Also extract all numbers explicitly stated in prompt
        for num in re.findall(r"\b\d+(?:\.\d+)?\b", prompt):
            try:
                fact_values.append(float(num))
            except ValueError:
                pass

        try:
            ai_text = gemini_client.generate_explanation(
                system_instruction="You are BizLens executive decision engine explaining a what-if financial scenario simulation.",
                user_prompt=prompt,
                facts=facts,
                temperature=0.1,
            )
            if ai_text:
                v_res = guardrail.verify_response(
                    text=ai_text.strip(),
                    fact_values=fact_values,
                )
                if v_res.passed:
                    return ai_text.strip()
                else:
                    logger.warning(
                        f"Scenario AI narrative guardrail failed ({len(v_res.violations)} violations). Using certified fallback."
                    )
            return fallback_summary
        except Exception as e:
            logger.warning(f"Scenario AI generation failed: {e}. Using certified fallback.")
            return fallback_summary

    def save_scenario(
        self,
        db: Session,
        dataset_id: str,
        name: str,
        drivers: DriverAdjustment,
        custom_assumptions: Optional[ElasticityAssumptions] = None,
    ) -> ScenarioRecordResponse:
        """Saves a configured scenario run to the database."""
        sim_res = self.simulate(db, dataset_id, drivers, custom_assumptions)

        version = (
            db.query(DatasetVersion)
            .join(Dataset, Dataset.active_version_id == DatasetVersion.id)
            .filter(Dataset.id == dataset_id)
            .first()
        )
        if not version:
            raise NotFoundError(f"Dataset '{dataset_id}' has no active version to save a scenario against.")

        scenario_row = Scenario(
            version_id=version.id,
            name=name,
            drivers=drivers.model_dump(),
            assumptions=(custom_assumptions or sim_res.assumptions).model_dump(),
            result={
                "metrics": sim_res.simulated_metrics.model_dump(),
                "deltas": sim_res.deltas,
            },
        )
        db.add(scenario_row)
        db.commit()
        db.refresh(scenario_row)

        return ScenarioRecordResponse(
            id=scenario_row.id,
            dataset_id=dataset_id,
            version_id=version.id,
            name=scenario_row.name,
            created_at=str(scenario_row.created_at),
            drivers=scenario_row.drivers,
            assumptions=scenario_row.assumptions,
            metrics=sim_res.simulated_metrics,
            deltas=sim_res.deltas,
        )

    def list_scenarios(
        self,
        db: Session,
        dataset_id: str,
    ) -> List[ScenarioRecordResponse]:
        """Lists all saved scenarios for the active dataset."""
        dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset:
            return []

        scenarios = (
            db.query(Scenario)
            .filter(Scenario.version_id == dataset.active_version_id)
            .order_by(Scenario.created_at.desc())
            .all()
        )

        res: List[ScenarioRecordResponse] = []
        for s in scenarios:
            m_dict = s.result.get("metrics", {})
            metrics_obj = ScenarioMetrics(
                revenue=m_dict.get("revenue", 0.0),
                revenue_formatted=m_dict.get("revenue_formatted", "₹0"),
                volume_units=m_dict.get("volume_units", 0),
                volume_formatted=m_dict.get("volume_formatted", "0 units"),
                cogs=m_dict.get("cogs", 0.0),
                cogs_formatted=m_dict.get("cogs_formatted", "₹0"),
                gross_profit=m_dict.get("gross_profit", 0.0),
                gross_profit_formatted=m_dict.get("gross_profit_formatted", "₹0"),
                gross_margin_pct=m_dict.get("gross_margin_pct", 0.0),
                avg_unit_price=m_dict.get("avg_unit_price", 0.0),
                avg_unit_cost=m_dict.get("avg_unit_cost", 0.0),
            )
            res.append(
                ScenarioRecordResponse(
                    id=s.id,
                    dataset_id=dataset_id,
                    version_id=s.version_id,
                    name=s.name,
                    created_at=str(s.created_at),
                    drivers=s.drivers,
                    assumptions=s.assumptions,
                    metrics=metrics_obj,
                    deltas=s.result.get("deltas", {}),
                )
            )
        return res

    def compare_scenarios(
        self,
        db: Session,
        dataset_id: str,
    ) -> ScenarioCompareResponse:
        """Returns baseline metrics alongside all saved scenarios for multi-scenario comparison."""
        _, base, _ = self.get_baseline_facts(db, dataset_id)
        baseline_metrics = ScenarioMetrics(
            revenue=base["revenue"],
            revenue_formatted=_format_currency_inr(base["revenue"]),
            volume_units=base["volume_units"],
            volume_formatted=_format_units(base["volume_units"], "orders" if base.get("volume_is_orders") else "units"),
            cogs=base["cogs"],
            cogs_formatted=_format_currency_inr(base["cogs"]),
            gross_profit=base["gross_profit"],
            gross_profit_formatted=_format_currency_inr(base["gross_profit"]),
            gross_margin_pct=base["gross_margin_pct"],
            avg_unit_price=base["avg_unit_price"],
            avg_unit_cost=base["avg_unit_cost"],
        )

        saved = self.list_scenarios(db, dataset_id)
        return ScenarioCompareResponse(
            dataset_id=dataset_id,
            baseline=baseline_metrics,
            scenarios=saved,
        )


scenario_engine = ScenarioEngine()

"""BizLens Dataset Suitability: decides, from a dataset's real columns, which panels it can power.

Every panel in BizLens is computed from the uploaded data. When a dataset does not contain what a
panel needs (for example no revenue column, or no date column for forecasting), the panel must say so
instead of showing invented numbers. This module is the single place that makes that decision.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import duckdb
from fastapi import status
from sqlalchemy.orm import Session

from app.core.errors import BizLensError
from app.core.logging import logger

ERR_DATASET_UNSUITABLE = "DATASET_UNSUITABLE"

# A dataset needs at least this many rows before any analysis means anything.
MIN_ROWS = 2

NUMERIC_TYPE_MARKERS = ("INT", "DOUBLE", "FLOAT", "DECIMAL", "NUMERIC", "REAL", "HUGEINT", "BIGINT")

PANEL_LABELS = {
    "dashboard": "Dashboard",
    "insights": "Business Insights",
    "forecast": "Forecast Observatory",
    "what_if": "What-If Analysis",
    "reports": "Reports",
    "ask": "Ask BizLens",
}


class DatasetUnsuitableError(BizLensError):
    """Raised when a panel is asked to analyse a dataset that cannot support it."""

    def __init__(self, message: str, reasons: Optional[List[str]] = None, capability: Optional[str] = None):
        super().__init__(
            ERR_DATASET_UNSUITABLE,
            message,
            status_code=422,
            details={"reasons": reasons or [message], "capability": capability},
        )


def _roles(mapping: Optional[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    roles: Dict[str, List[Dict[str, Any]]] = {}
    for col, item in (mapping or {}).items():
        if hasattr(item, "model_dump"):
            item = item.model_dump()
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        if role:
            roles.setdefault(role, []).append({"column": col, **item})
    return roles


def _is_numeric(item: Dict[str, Any]) -> bool:
    dtype = str(item.get("data_type") or "").upper()
    return any(m in dtype for m in NUMERIC_TYPE_MARKERS)


def _numeric_columns_with_values(parquet_path: Optional[Path], columns: List[str]) -> Dict[str, bool]:
    """Checks with DuckDB that each column really holds non-zero numbers (not all empty or all 0)."""
    result = {c: True for c in columns}
    if not parquet_path or not columns:
        return result
    try:
        p = Path(parquet_path)
        if not p.exists():
            return result
        con = duckdb.connect()
        try:
            p_str = str(p).replace("\\", "/").replace("'", "''")
            for col in columns:
                c = col.replace('"', '""')
                row = con.execute(
                    f"""SELECT COUNT(*) FILTER (WHERE TRY_CAST("{c}" AS DOUBLE) IS NOT NULL
                                           AND TRY_CAST("{c}" AS DOUBLE) <> 0)
                        FROM read_parquet('{p_str}')"""
                ).fetchone()
                result[col] = bool(row and row[0] and row[0] > 0)
        finally:
            con.close()
    except Exception as e:  # never block on the check itself
        logger.warning("Suitability value check skipped: %s", e)
    return result


def assess(mapping: Optional[Dict[str, Any]], row_count: int, parquet_path: Optional[Path] = None) -> Dict[str, Any]:
    """Returns {"level", "usable", "reasons", "capabilities", "missing"} for a dataset version.

    level: "ready"    every panel can run
           "limited"  core panels run, some need columns the file does not have
           "unusable" BizLens cannot analyse this file at all (wrong kind of dataset)
    """
    roles = _roles(mapping)
    reasons: List[str] = []

    revenue_cols = [r for r in roles.get("revenue", []) if _is_numeric(r)]
    profit_cols = [r for r in roles.get("profit", []) if _is_numeric(r)]
    cost_cols = [r for r in roles.get("cost", []) if _is_numeric(r)]
    date_cols = roles.get("date", [])
    dimension_cols = roles.get("category", []) + roles.get("region", []) + roles.get("product", []) + roles.get("customer", [])

    if roles.get("revenue") and not revenue_cols:
        reasons.append("The column marked as revenue does not contain numbers.")

    # Make sure the money columns really contain values
    checks = _numeric_columns_with_values(parquet_path, [r["column"] for r in revenue_cols + profit_cols + cost_cols])
    revenue_cols = [r for r in revenue_cols if checks.get(r["column"], True)]
    profit_cols = [r for r in profit_cols if checks.get(r["column"], True)]
    cost_cols = [r for r in cost_cols if checks.get(r["column"], True)]

    has_revenue = bool(revenue_cols)
    has_cost_basis = bool(cost_cols or profit_cols)
    has_date = bool(date_cols)
    has_dimension = bool(dimension_cols)

    unusable = False
    if row_count < MIN_ROWS:
        unusable = True
        reasons.append(f"The file has only {row_count} row(s). BizLens needs at least {MIN_ROWS} rows of business records to compare anything.")
    if not has_revenue:
        unusable = True
        qty_cols = [r["column"] for r in roles.get("quantity", [])]
        if qty_cols:
            reasons.append(
                f"This file has units ('{qty_cols[0]}') but no sales amount column (for example 'sales', "
                "'revenue', 'amount'), so revenue, profit and forecasts can't be calculated."
            )
        else:
            reasons.append(
                "No sales or revenue column was found (for example 'sales', 'revenue', 'amount'). "
                "BizLens analyses business transactions, so this file looks like the wrong kind of dataset."
            )

    missing: Dict[str, List[str]] = {}

    def need(cap: str, ok: bool, msg: str):
        if not ok:
            missing.setdefault(cap, []).append(msg)

    for cap in PANEL_LABELS:
        need(cap, has_revenue, "a sales / revenue column")
    need("forecast", has_date, "a date column")
    need("what_if", has_cost_basis, "a cost or profit column")
    need("insights", has_dimension or has_date, "a category, region, product or date column")

    if unusable:
        capabilities = {cap: False for cap in PANEL_LABELS}
    else:
        capabilities = {cap: cap not in missing for cap in PANEL_LABELS}

    level = "unusable" if unusable else ("ready" if all(capabilities.values()) else "limited")
    return {
        "level": level,
        "usable": not unusable,
        "reasons": reasons,
        "capabilities": capabilities,
        "missing": missing,
        "detected_roles": {role: [r["column"] for r in items] for role, items in roles.items()},
    }


def assess_dataset(db: Session, dataset_id: str) -> Optional[Dict[str, Any]]:
    """Loads a dataset's active version and mapping and assesses it. Returns None if not found."""
    from app.db.models import ColumnMapping, Dataset, DatasetVersion

    dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not dataset or not dataset.active_version_id:
        return None
    version = db.query(DatasetVersion).filter(DatasetVersion.id == dataset.active_version_id).first()
    if not version:
        return None
    mapping = db.query(ColumnMapping).filter(ColumnMapping.version_id == version.id).first()
    try:
        path = version.resolved_parquet_path
    except Exception:
        path = None
    return assess(mapping.mapping if mapping else None, version.row_count or 0, path)


def require(db: Session, dataset_id: Optional[str], capability: str) -> None:
    """Raises DatasetUnsuitableError when the dataset cannot power the given panel."""
    if not dataset_id:
        return
    result = assess_dataset(db, dataset_id)
    if result is None:
        return  # unknown id: let the endpoint report not-found its own way
    if result["capabilities"].get(capability, True):
        return
    panel = PANEL_LABELS.get(capability, capability)
    if not result["usable"]:
        raise DatasetUnsuitableError(
            f"This dataset can't be analysed: {result['reasons'][0]}", result["reasons"], capability
        )
    needs = result["missing"].get(capability, [])
    msg = f"{panel} needs {' and '.join(needs)}, and this dataset doesn't have one."
    raise DatasetUnsuitableError(msg, [msg], capability)

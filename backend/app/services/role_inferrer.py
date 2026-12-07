"""BizLens Column Role Inferrer: Two-tier deterministic heuristic and Gemini AI semantic column role classifier with confidence scoring and provenance."""

import re
import unicodedata
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass
from rapidfuzz import fuzz

from app.core.config import settings
from app.core.logging import logger
from app.services.profiler import ColumnProfile

ROLE_TAXONOMY = [
    "date",
    "revenue",
    "profit",
    "cost",
    "quantity",
    "category",
    "region",
    "product",
    "customer",
    "margin",
    "discount",
    "id",
    "text",
    "other",
]

# Roles that hold money amounts. A numeric column only gets one of these roles when its
# NAME says so: a column of big numbers (roll numbers, temperatures, phone numbers) is
# never treated as revenue just because of its values.
MONEY_ROLES = {"revenue", "profit", "cost", "margin", "discount"}

# Below this score a column has no real evidence for any role and is labelled "other".
MIN_ROLE_EVIDENCE = 0.45

ID_TOKENS = {"id", "no", "num", "number", "code", "key", "roll", "uid", "uuid", "pk"}

# Standard synonym dictionaries for enterprise & Indian commerce datasets
ROLE_SYNONYMS: Dict[str, List[str]] = {
    "date": [
        "fecha", "datum", "data", "tarikh", "dinank", 
        "date", "order_date", "invoice_date", "txn_date", "timestamp", "created_at",
        "sale_date", "billing_date", "period", "month", "year", "quarter", "day",
        "transaction_date", "ship_date", "dispatch_date"
    ],
    "revenue": [
        "ventas", "venta", "importe", "ingresos", "umsatz", "vendas", "faturamento", "receita", "ventes", "chiffre_affaires", "fatturato", "bikri", 
        "revenue", "sales", "total_sales", "amount", "total_amount", "gross_sales",
        "turnover", "net_sales", "price", "unit_price", "selling_price", "mrp",
        "bill_amount", "invoice_value", "total", "subtotal", "gmv", "amt", "sale_amount",
        "order_value", "sales_amount", "net_amount", "gross_amount", "income"
    ],
    "profit": [
        "beneficio", "ganancia", "utilidad", "gewinn", "lucro", "benefice", "munafa", 
        "profit", "net_profit", "gross_profit", "operating_profit", "total_profit",
        "earnings", "net_income", "ebitda", "ebit"
    ],
    "cost": [
        "coste", "costo", "costos", "costes", "kosten", "custo", "cout", "kharcha", 
        "cost", "cogs", "unit_cost", "purchase_cost", "purchase_price", "expense",
        "wholesale_cost", "cost_price", "procurement_cost", "landed_cost", "expenditure"
    ],
    "quantity": [
        "cantidad", "menge", "anzahl", "quantidade", "quantite", "quantita", "matra", 
        "quantity", "qty", "units", "units_sold", "volume", "count", "items",
        "order_qty", "sales_volume", "pieces", "nos", "packages", "stock"
    ],
    "category": [
        "categoria", "kategorie", "categorie", "familia", "rubro", 
        "category", "sub_category", "department", "dept", "product_category", "segment",
        "line", "group", "class", "family", "product_type", "vertical", "division"
    ],
    "region": [
        "region", "ciudad", "pais", "estado", "provincia", "stadt", "land", "cidade", "ville", "pays", "regione", 
        "state", "city", "region", "zone", "territory", "province", "country",
        "district", "location", "hub", "pincode", "postal_code", "zip", "place",
        "destination", "origin", "area"
    ],
    "product": [
        "producto", "articulo", "produkt", "artikel", "produto", "produit", 
        "product", "product_name", "item", "item_name", "sku", "description",
        "product_description", "title", "item_description", "article", "model"
    ],
    "customer": [
        "cliente", "kunde", "client", 
        "customer", "customer_name", "client", "client_name", "buyer", "account_name",
        "consumer", "customer_id", "party_name", "dealer", "distributor"
    ],
    "margin": [
        "margin", "gross_margin", "profit_margin", "margin_percentage", "markup",
        "net_margin", "margin_pct", "profit_pct", "spread"
    ],
    "discount": [
        "discount", "discount_amount", "discount_percentage", "rebate", "markdown",
        "concession", "scheme_discount", "promo_discount", "disc"
    ],
    "id": [
        "id", "order_id", "invoice_id", "transaction_id", "txn_id", "bill_no",
        "invoice_no", "doc_no", "order_number", "trans_id", "code", "reference_no"
    ],
    "text": [
        "customer_feedback", "feedback", "review", "reviews", "notes", "remarks", "comments", "address", "memo", "details", "narrative"
    ],
}

KNOWN_INDIAN_STATES_AND_CITIES = {
    "karnataka", "maharashtra", "delhi", "tamil nadu", "telangana", "uttar pradesh",
    "gujarat", "west bengal", "rajasthan", "kerala", "bengaluru", "bangalore", "mumbai",
    "delhi", "hyderabad", "chennai", "kolkata", "pune", "ahmedabad", "jaipur"
}


@dataclass
class RoleInference:
    column_name: str
    original_name: str
    suggested_role: str
    confidence: float
    reasoning: str
    alternative_roles: List[Tuple[str, float]]
    confirmed: bool = False


def _tokens(text: str) -> List[str]:
    """Splits a column name into lowercase words: 'Order_Date' / 'orderDate' -> ['order', 'date']."""
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    return [t for t in re.split(r"[^a-zA-Z0-9]+", text.lower()) if t]


class ColumnRoleInferrer:
    def infer_roles(
        self,
        profiles: Dict[str, ColumnProfile],
        sample_rows: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, RoleInference]:
        """Infers semantic roles for all columns using deterministic rules with optional LLM refinement."""
        inferences: Dict[str, RoleInference] = {}

        for col_name, profile in profiles.items():
            inference = self._infer_single_column(profile)
            inferences[col_name] = inference

        self._demote_unit_values(inferences)

        # If any columns have low confidence (< 0.85) and Gemini API key is configured, refine via Gemini
        low_confidence_cols = [
            (col_name, inf)
            for col_name, inf in inferences.items()
            if inf.confidence < 0.85
        ]

        if low_confidence_cols and settings.GEMINI_API_KEY:
            try:
                self._refine_with_gemini(low_confidence_cols, profiles, inferences)
            except Exception as e:
                logger.warning("Gemini role refinement skipped: %s", e)

        return inferences

    @staticmethod
    def _demote_unit_values(inferences: Dict[str, RoleInference]) -> None:
        """A per-unit price or cost must never be summed as revenue or cost when the file
        also has a real total (or BizLens derived one as quantity x unit price)."""
        unit_words = {"price", "rate", "mrp", "unit", "each", "per"}

        def is_unit(col: str) -> bool:
            low = col.lower()
            return bool(set(_tokens(col)) & unit_words) or low.startswith("unit") or low.endswith("price")

        for role in ("revenue", "cost"):
            cols = [c for c, inf in inferences.items() if inf.suggested_role == role]
            if len(cols) < 2:
                continue
            unit_cols = [c for c in cols if is_unit(c)]
            totals = [c for c in cols if c not in unit_cols]
            if not totals:
                continue
            for c in unit_cols:
                inf = inferences[c]
                inf.alternative_roles = [(role, inf.confidence)] + inf.alternative_roles[:2]
                inf.suggested_role = "other"
                inf.reasoning = f"per-unit value; totals come from '{totals[0]}'"

    def _infer_single_column(self, profile: ColumnProfile) -> RoleInference:
        """Tier 1: High-precision deterministic heuristic scoring."""
        name = profile.column_name.lower()
        orig = profile.original_name.lower()
        family = profile.semantic_family

        scores: Dict[str, float] = {role: 0.05 for role in ROLE_TAXONOMY}
        reasons: Dict[str, List[str]] = {role: [] for role in ROLE_TAXONOMY}

        # 1. Name matches. Synonyms are matched as whole name parts ("humidity" must not
        # match "id", "roll_no" must not match "no" inside another word).
        tokens = set(_tokens(name)) | set(_tokens(orig))
        for role, syns in ROLE_SYNONYMS.items():
            if name in syns or orig in syns:
                scores[role] += 0.85
                reasons[role].append(f"exact name match '{orig}'")
                continue
            for s in syns:
                s_tokens = _tokens(s)
                if s_tokens and all(t in tokens for t in s_tokens):
                    scores[role] += 0.55
                    reasons[role].append(f"name contains '{s}'")
                    break
                if len(s) >= 5 and (s in name or s in orig):
                    scores[role] += 0.50
                    reasons[role].append(f"contains keyword '{s}'")
                    break
                ratio = fuzz.token_sort_ratio(orig, s)
                if len(s) >= 5 and ratio > 88:
                    scores[role] += 0.45
                    reasons[role].append(f"fuzzy match '{s}' ({ratio}%)")
                    break

        # "total_cost" or "total_profit" contain the revenue word "total" but are not sales.
        if tokens & {"cost", "costs", "cogs", "expense", "expenses", "spend", "coste", "costo", "custo", "kosten"}:
            scores["revenue"] = max(0.0, scores["revenue"] - 0.45)
        if tokens & {"profit", "margin", "earnings"}:
            scores["revenue"] = max(0.0, scores["revenue"] - 0.45)

        has_id_token = bool(tokens & ID_TOKENS)

        # 2. Semantic Data Type & Value Distribution Signals
        if family == "temporal":
            scores["date"] += 0.70
            reasons["date"].append("temporal SQL data type")
        elif family == "numeric":
            scores["date"] -= 0.30
            # Numeric column can be revenue, cost, quantity, margin, discount
            if profile.numeric_stats:
                max_v = profile.numeric_stats.get("max")
                min_v = profile.numeric_stats.get("min")
                zeros = profile.numeric_stats.get("zeros_count", 0)

                if max_v is not None and max_v <= 1.0 and (min_v is None or min_v >= 0.0):
                    scores["margin"] += 0.30
                    scores["discount"] += 0.30
                    reasons["margin"].append("fractional range (0 to 1)")

                # Value magnitude only strengthens a money role the column NAME already
                # suggests; on its own it never makes a column revenue or cost.
                if max_v is not None and max_v > 1000:
                    for role in ("revenue", "cost", "profit"):
                        if scores[role] > 0.3:
                            scores[role] += 0.15
                            reasons[role].append(f"large positive magnitude (max: {max_v})")

                # Integer columns only count as quantity when the name supports it.
                if "INT" in profile.duckdb_type and scores["quantity"] > 0.3:
                    scores["quantity"] += 0.15
                    reasons["quantity"].append("integer count distribution")

                # Numeric identifiers (roll_no, emp_id, pincode-like codes)
                if has_id_token and scores["id"] < 0.5 and max(scores[r] for r in MONEY_ROLES | {"quantity"}) < 0.5:
                    scores["id"] += 0.60
                    reasons["id"].append("numeric identifier name")

        elif family == "categorical":
            # Categorical cannot be revenue or cost
            scores["revenue"] = max(0.0, scores["revenue"] - 0.50)
            scores["cost"] = max(0.0, scores["cost"] - 0.50)
            scores["quantity"] = max(0.0, scores["quantity"] - 0.50)

            # Check for geographic values in top values
            if profile.categorical_stats and profile.categorical_stats.get("top_values"):
                top_vals = [
                    str(tv.get("value", "")).lower()
                    for tv in profile.categorical_stats["top_values"]
                ]
                geo_matches = [v for v in top_vals if v in KNOWN_INDIAN_STATES_AND_CITIES]
                if geo_matches:
                    scores["region"] += 0.75
                    reasons["region"].append(f"matched regional locations: {geo_matches[:3]}")

            # Unique / ID check
            if profile.is_unique or profile.cardinality_ratio > 0.8:
                if has_id_token or name.endswith("id"):
                    scores["id"] += 0.60
                    reasons["id"].append("high uniqueness with ID suffix")
                else:
                    scores["product"] += 0.25
                    scores["customer"] += 0.25

            # Low to medium cardinality indicates category
            if 2 <= profile.distinct_count <= 40 and not profile.is_unique:
                if any(k in name for k in ["priority", "mode", "ship_mode", "status"]):
                    scores["category"] = max(0.05, scores["category"] - 0.30)
                else:
                    scores["category"] += 0.45
                    reasons["category"].append(f"discrete cardinality ({profile.distinct_count} unique classes)")

            if name in ("category", "product_category", "productcategory", "item_category", "department"):
                scores["category"] += 0.50
                reasons["category"].append("canonical category column name")

        # Sort candidates by score
        sorted_candidates = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        top_role, top_score = sorted_candidates[0]
        if top_score < MIN_ROLE_EVIDENCE:
            # No real evidence for any business role: never guess (a tie used to fall
            # through to "revenue", turning temperatures into sales).
            top_role = "other" if family == "numeric" else "text"
            top_score = 0.5
            reasons[top_role] = ["no business-role evidence in name or values"]
        # Normalize score into [0.1, 0.99]
        normalized_confidence = min(0.99, max(0.20, round(top_score, 2)))

        reasoning_text = "; ".join(reasons.get(top_role, ["heuristic rules"]))
        if not reasoning_text:
            reasoning_text = f"best heuristic alignment with {top_role}"

        alternatives = [
            (role, round(score, 2))
            for role, score in sorted_candidates[1:4]
            if score > 0.2
        ]

        return RoleInference(
            column_name=profile.column_name,
            original_name=profile.original_name,
            suggested_role=top_role,
            confidence=normalized_confidence,
            reasoning=reasoning_text,
            alternative_roles=alternatives,
            confirmed=False,
        )

    def _refine_with_gemini(
        self,
        low_confidence_cols: List[Tuple[str, RoleInference]],
        profiles: Dict[str, ColumnProfile],
        inferences: Dict[str, RoleInference],
    ):
        """Tier 2: LLM refinement using Gemini Flash for ambiguous columns."""
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.GEMINI_API_KEY)

        columns_payload = []
        for col_name, inf in low_confidence_cols:
            prof = profiles[col_name]
            top_vals = []
            if prof.categorical_stats and prof.categorical_stats.get("top_values"):
                top_vals = [tv["value"] for tv in prof.categorical_stats["top_values"][:3]]
            columns_payload.append({
                "column_name": prof.original_name,
                "clean_name": col_name,
                "data_type": prof.duckdb_type,
                "distinct_count": prof.distinct_count,
                "sample_values": top_vals,
                "heuristic_guess": inf.suggested_role,
            })

        system_instruction = (
            "You are a semantic data architect for BizLens enterprise intelligence. "
            "Given column metadata, map each column to the most accurate role from this taxonomy: "
            f"{', '.join(ROLE_TAXONOMY)}. "
            "Output JSON object with a 'classifications' array."
        )

        prompt = (
            f"Allowed roles: {ROLE_TAXONOMY}\n"
            f"Columns to classify:\n{columns_payload}\n\n"
            "Return JSON matching: {\"classifications\": [{\"clean_name\": str, \"role\": str, \"confidence\": float, \"reasoning\": str}]}"
        )

        response = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                response_mime_type="application/json",
                temperature=0.0,
            ),
        )

        import json
        data = json.loads(response.text)
        for item in data.get("classifications", []):
            col_name = item.get("clean_name")
            role = item.get("role")
            conf = item.get("confidence", 0.90)
            reason = item.get("reasoning", "Refined via Gemini Flash")

            if col_name in inferences and role in ROLE_TAXONOMY:
                orig_inf = inferences[col_name]
                inferences[col_name] = RoleInference(
                    column_name=orig_inf.column_name,
                    original_name=orig_inf.original_name,
                    suggested_role=role,
                    confidence=min(0.99, max(orig_inf.confidence, conf)),
                    reasoning=f"AI Refinement: {reason}",
                    alternative_roles=orig_inf.alternative_roles,
                    confirmed=False,
                )


role_inferrer = ColumnRoleInferrer()

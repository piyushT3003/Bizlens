"""Smart cleaning for real-world uploads.

Business files rarely arrive clean. This module turns what people actually export from
Excel, Tally, Shopify, POS systems or Kaggle into a typed table BizLens can analyse:

* text encodings (UTF-8, UTF-8 with BOM, UTF-16, Windows-1252 / Latin-1)
* delimiters (comma, semicolon, tab, pipe)
* report-style sheets with title rows above the header, blank rows, a TOTAL row at the
  bottom, the header repeated half way down, and workbooks with several sheets
* amounts written as text: "₹1,23,456.00", "Rs. 4,500", "$1,200.50", "1.234,56 €",
  "(1,200)" or "1200-" for negatives, "12%"
* dates in any common layout: 2024-01-31, 31/01/2024, 01/31/2024, 31-Jan-2024,
  Jan-2024, "Q1 2024", 20240131, Excel serial numbers (45322) and Unix timestamps
* line-item files with quantity and unit price but no sales column (revenue is derived
  as quantity x unit price, and total cost as quantity x unit cost)

The decisions are made on a sample of each column in Python, then applied to the whole
table with DuckDB SQL, so large files (a million rows) stay fast and memory-light.
Every change is reported back as a plain-English note for the data-quality panel.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import duckdb
import pandas as pd

SAMPLE_VALUES = 4000
HEADER_SCAN_ROWS = 30
TYPE_ACCEPT_RATIO = 0.95  # share of sampled values that must parse before a column is converted
DATE_ACCEPT_RATIO = 0.90

NULL_TOKENS = ("", "na", "n/a", "#n/a", "null", "none", "nan", "-", "--", "—", "nil", "#value!", "#ref!", "#div/0!")

CURRENCY_RE = r"(?i)(rs\.?|inr|usd|eur|gbp|aud|cad|sgd|aed|₹|\$|€|£|¥|\s|')"
_CURRENCY_PY = re.compile(CURRENCY_RE)
_EURO_NUMBER = re.compile(r"^-?\d{1,3}(\.\d{3})+(,\d+)?$|^-?\d+,\d{1,2}$")
_PLAIN_NUMBER = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")
_QUARTER = re.compile(r"^(?:q([1-4])[\s\-/]*(\d{4})|(\d{4})[\s\-/]*q([1-4]))$", re.I)
_TOTAL_ROW = r"^\s*(grand\s*|sub\s*-?\s*)?totals?\b"

DATE_NAME_TOKENS = {"date", "day", "dt", "time", "timestamp", "month", "period", "created", "updated", "at", "on", "week", "year", "quarter", "fy"}
QTY_TOKENS = {"qty", "quantity", "units", "unit", "pieces", "pcs", "nos", "count", "volume"}
UNIT_PRICE_NAMES = {
    "price", "unit_price", "unitprice", "selling_price", "sale_price", "rate", "unit_rate", "mrp",
    "price_each", "price_per_unit", "list_price", "item_price", "sp",
}
UNIT_COST_NAMES = {"unit_cost", "unitcost", "cost_per_unit", "cost_each", "purchase_price_per_unit", "unit_purchase_price"}
REVENUE_NAME_TOKENS = {
    "revenue", "sales", "amount", "amt", "turnover", "gmv", "total", "subtotal", "income", "value", "billing",
}
COST_TOTAL_TOKENS = {"cost", "cogs", "expense", "expenses", "expenditure", "spend"}

DATE_FORMATS: List[str] = [
    "%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d",
    "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y", "%m-%d-%Y", "%d.%m.%Y",
    "%d/%m/%y", "%m/%d/%y", "%d-%m-%y", "%m-%d-%y",
    "%d-%b-%Y", "%d-%b-%y", "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%b %d %Y",
    "%d-%B-%Y", "%Y-%b-%d",
    "%b-%Y", "%b-%y", "%b %Y", "%B %Y", "%B-%Y", "%Y-%m", "%m/%Y", "%m-%Y", "%Y%m%d",
]
TIME_SUFFIXES = ["", " %H:%M", " %H:%M:%S", "T%H:%M:%S", " %I:%M %p", " %I:%M:%S %p", "T%H:%M:%S.%f", " %H:%M:%S.%f"]
# Formats that only make sense as a pair; never mix the two inside one column.
_DAY_FIRST = {"%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y", "%d.%m.%Y"}
_MONTH_FIRST = {"%m/%d/%Y", "%m-%d-%Y", "%m/%d/%y", "%m-%d-%y"}


@dataclass
class CleanColumn:
    original_name: str
    clean_name: str


@dataclass
class CleaningOutcome:
    """Result of load_clean_table: the cleaned table lives in DuckDB as `clean_data`."""

    columns: List[CleanColumn]
    notes: List[str] = field(default_factory=list)


# --------------------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------------------

def name_tokens(name: str) -> List[str]:
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", str(name))
    return [t for t in re.split(r"[^a-zA-Z0-9]+", text.lower()) if t]


def _joined(name: str) -> str:
    return "_".join(name_tokens(name))


def _q(ident: str) -> str:
    return '"' + ident.replace('"', '""') + '"'


def _lit(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def parse_number(raw: str, euro: bool = False) -> Optional[float]:
    """Python twin of the SQL number expression; used to decide whether a column is numeric."""
    v = str(raw).strip()
    if not v or v.lower() in NULL_TOKENS:
        return None
    negative = False
    if v.startswith("(") and v.endswith(")"):
        negative, v = True, v[1:-1]
    v = _CURRENCY_PY.sub("", v)
    if v.endswith("-") and len(v) > 1:
        negative, v = True, v[:-1]
    if v.lower().endswith("cr") or v.lower().endswith("dr"):
        v = v[:-2]
    pct = v.endswith("%")
    if pct:
        v = v[:-1]
    if euro:
        v = v.replace(".", "").replace(",", ".")
    else:
        v = v.replace(",", "")
    if not _PLAIN_NUMBER.match(v):
        return None
    out = float(v)
    if pct:
        out /= 100.0
    return -out if negative else out


def _number_sql(col: str, euro: bool, pct: bool) -> str:
    """DuckDB expression that mirrors parse_number for a VARCHAR column."""
    v = f"trim({_q(col)})"
    s = f"regexp_replace({v}, {_lit(CURRENCY_RE.replace('(?i)', ''))}, '', 'gi')"
    s = f"regexp_replace({s}, '^\\((.*)\\)$', '-\\1')"          # (1,200) -> -1,200
    s = f"regexp_replace({s}, '^(.+)-$', '-\\1')"               # 1200-   -> -1200
    s = f"regexp_replace({s}, '(?i)(cr|dr)$', '')"
    if euro:
        s = f"replace(replace({s}, '.', ''), ',', '.')"
    else:
        s = f"replace({s}, ',', '')"
    num = f"TRY_CAST(replace({s}, '%', '') AS DOUBLE)"
    if pct:
        num = f"(CASE WHEN {s} LIKE '%\\%' ESCAPE '\\' THEN {num} / 100.0 ELSE {num} END)"
    return num


def _null_guard(col: str, expr: str) -> str:
    tokens = ", ".join(_lit(t) for t in NULL_TOKENS)
    return f"CASE WHEN {_q(col)} IS NULL OR lower(trim({_q(col)})) IN ({tokens}) THEN NULL ELSE {expr} END"


def _try_date(value: str, fmt: str) -> Optional[datetime]:
    try:
        return datetime.strptime(value, fmt)
    except ValueError:
        return None


# --------------------------------------------------------------------------------------
# Reading raw files into an all-text DuckDB table
# --------------------------------------------------------------------------------------

def _detect_encoding(path: Path) -> str:
    with open(path, "rb") as f:
        head = f.read(4)
    if head.startswith(b"\xff\xfe") or head.startswith(b"\xfe\xff"):
        return "utf-16"
    if head.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    decoder_ok = True
    with open(path, "rb") as f:
        import codecs

        dec = codecs.getincrementaldecoder("utf-8")()
        try:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                dec.decode(chunk)
            dec.decode(b"", final=True)
        except UnicodeDecodeError:
            decoder_ok = False
    if decoder_ok:
        return "utf-8"
    with open(path, "rb") as f:
        data = f.read()
    try:
        data.decode("cp1252")
        return "cp1252"
    except UnicodeDecodeError:
        return "latin-1"


def _transcode_to_utf8(path: Path, encoding: str) -> Path:
    target = path.with_name(path.stem + ".utf8" + path.suffix)
    with open(path, "r", encoding=encoding, errors="replace", newline="") as src, open(
        target, "w", encoding="utf-8", newline=""
    ) as dst:
        for chunk in iter(lambda: src.read(1 << 20), ""):
            dst.write(chunk)
    return target


def _detect_delimiter(sample: str) -> str:
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        lines = [ln for ln in sample.splitlines()[:30] if ln.strip()]
        best, best_score = ",", -1.0
        for d in [",", ";", "\t", "|"]:
            counts = [ln.count(d) for ln in lines]
            if not counts or max(counts) == 0:
                continue
            mode = max(set(counts), key=counts.count)
            score = counts.count(mode) / len(counts) * min(mode, 50)
            if score > best_score:
                best, best_score = d, score
        return best


def _is_numberish(cell: str) -> bool:
    return parse_number(cell) is not None


def find_header_row(rows: Sequence[Sequence[object]]) -> Optional[int]:
    """Index of the header row among the first rows of a sheet, or None if there is none.

    Report exports often start with a title, a company name or a 'generated on' line.
    The header is the first row that is about as wide as the data and is mostly text."""
    widths = [sum(1 for c in r if str(c).strip() not in ("", "nan", "None")) for r in rows]
    if not widths or max(widths) == 0:
        return None
    # The data width: the widest row shape that repeats (title lines are narrow).
    repeated = [w for w in set(widths) if w and widths.count(w) >= 2]
    typical = max(repeated) if repeated else max(widths)
    need = max(1, -(-typical * 6 // 10))  # ceil(60%)
    for i, row in enumerate(rows):
        cells = [str(c).strip() for c in row if str(c).strip() not in ("", "nan", "None")]
        if len(cells) < need:
            continue
        textual = sum(1 for c in cells if not _is_numberish(c))
        if textual / len(cells) >= 0.5:
            return i
        return None  # the first full-width row is data: the file has no header
    return None


def _header_names(header: Sequence[object], width: int) -> List[str]:
    names = []
    for idx in range(width):
        raw = header[idx] if idx < len(header) else ""
        text = re.sub(r"\s+", " ", str(raw if raw is not None else "")).strip()
        if text.lower() in ("", "nan", "none") or text.lower().startswith("unnamed:"):
            text = f"column_{idx + 1}"
        names.append(text)
    return names


def _load_delimited(con: duckdb.DuckDBPyConnection, path: Path, notes: List[str], ext: str) -> List[str]:
    encoding = _detect_encoding(path)
    read_path = path
    if encoding not in ("utf-8", "utf-8-sig"):
        read_path = _transcode_to_utf8(path, encoding)
        notes.append(f"Converted the file from {encoding.upper()} text encoding to UTF-8.")
    with open(read_path, "r", encoding="utf-8-sig", errors="replace", newline="") as f:
        sample = f.read(256 * 1024)
    delimiter = "\t" if ext == ".tsv" and "\t" in sample else _detect_delimiter(sample)
    if delimiter != ",":
        label = {"\t": "tab", ";": "semicolon", "|": "pipe"}.get(delimiter, delimiter)
        notes.append(f"Detected {label}-separated columns.")

    rows = list(csv.reader(io.StringIO(sample), delimiter=delimiter))[:HEADER_SCAN_ROWS]
    rows = [r for r in rows]
    width = max((len(r) for r in rows), default=0)
    if width == 0:
        raise ValueError("The file has no readable rows.")
    header_idx = find_header_row(rows)
    if header_idx is None:
        names = [f"column_{i + 1}" for i in range(width)]
        skip = 0
        notes.append("No header row was found, so columns were named column_1, column_2, ...")
    else:
        names = _header_names(rows[header_idx], width)
        # Ignore trailing columns with no header and no data (common 'Sales,,,' exports)
        skip = sum(1 for _ in rows[: header_idx + 1])
        if header_idx > 0:
            notes.append(f"Skipped {header_idx} title line(s) above the column headers.")
    # csv rows can span lines when quoted; count physical lines to skip instead.
    physical_skip = _physical_lines_for_rows(sample, delimiter, skip)

    unique = _unique_raw_names(names)
    cols = ", ".join(f"{_lit(n)}: 'VARCHAR'" for n in unique)
    con.execute(
        f"""CREATE TABLE raw_data AS SELECT * FROM read_csv({_lit(read_path.as_posix())},
            delim={_lit(delimiter)}, header=false, skip={physical_skip}, columns={{{cols}}},
            quote='"', escape='"', null_padding=true, ignore_errors=true, auto_detect=false)"""
    )
    if read_path != path:
        read_path.unlink(missing_ok=True)
    return names


def _physical_lines_for_rows(sample: str, delimiter: str, n_rows: int) -> int:
    if n_rows == 0:
        return 0
    buf = io.StringIO(sample)
    reader = csv.reader(buf, delimiter=delimiter)
    for _ in range(n_rows):
        next(reader, None)
    return reader.line_num


def _unique_raw_names(names: List[str]) -> List[str]:
    seen: Dict[str, int] = {}
    out = []
    for n in names:
        key = n.lower()
        if key in seen:
            seen[key] += 1
            out.append(f"{n}__{seen[key]}")
        else:
            seen[key] = 0
            out.append(n)
    return out


def _load_excel(con: duckdb.DuckDBPyConnection, path: Path, notes: List[str]) -> List[str]:
    engine = "xlrd" if path.suffix.lower() == ".xls" else None
    sheets: Dict[str, pd.DataFrame] = pd.read_excel(path, sheet_name=None, header=None, dtype=object, engine=engine)
    if not sheets:
        raise ValueError("The workbook has no sheets.")
    # The data sheet is the one with the most filled cells (not always the first one).
    name, frame = max(sheets.items(), key=lambda kv: int(kv[1].notna().sum().sum()))
    if len(sheets) > 1:
        notes.append(f"Workbook has {len(sheets)} sheets; analysed '{name}', the one with the most data.")
    frame = frame.dropna(how="all").dropna(axis=1, how="all").reset_index(drop=True)
    if frame.empty:
        raise ValueError("The workbook's sheets are empty.")
    head_rows = frame.head(HEADER_SCAN_ROWS).astype(object).where(frame.head(HEADER_SCAN_ROWS).notna(), "").values.tolist()
    header_idx = find_header_row(head_rows)
    width = frame.shape[1]
    if header_idx is None:
        names = [f"column_{i + 1}" for i in range(width)]
        body = frame
        notes.append("No header row was found, so columns were named column_1, column_2, ...")
    else:
        names = _header_names(head_rows[header_idx], width)
        body = frame.iloc[header_idx + 1 :]
        if header_idx > 0:
            notes.append(f"Skipped {header_idx} title line(s) above the column headers.")

    def to_text(v: object) -> Optional[str]:
        if v is None or (isinstance(v, float) and pd.isna(v)):
            return None
        if isinstance(v, (pd.Timestamp, datetime)):
            return v.strftime("%Y-%m-%d %H:%M:%S") if (v.hour or v.minute or v.second) else v.strftime("%Y-%m-%d")
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return str(v)

    text = pd.DataFrame({n: body.iloc[:, i].map(to_text) for i, n in enumerate(_unique_raw_names(names))})
    text = text.astype("string")
    con.register("excel_frame", text)
    con.execute("CREATE TABLE raw_data AS SELECT * FROM excel_frame")
    con.unregister("excel_frame")
    return names


def _load_typed(con: duckdb.DuckDBPyConnection, path: Path, ext: str) -> List[str]:
    if ext == ".parquet":
        con.execute(f"CREATE TABLE raw_data AS SELECT * FROM read_parquet({_lit(path.as_posix())})")
    else:
        try:
            con.execute(f"CREATE TABLE raw_data AS SELECT * FROM read_json_auto({_lit(path.as_posix())})")
        except duckdb.Error:
            frame = pd.read_json(path)
            con.register("json_frame", frame)
            con.execute("CREATE TABLE raw_data AS SELECT * FROM json_frame")
            con.unregister("json_frame")
    return [r[0] for r in con.execute("DESCRIBE raw_data").fetchall()]


# --------------------------------------------------------------------------------------
# Column typing
# --------------------------------------------------------------------------------------

def _sample(con: duckdb.DuckDBPyConnection, col: str) -> List[str]:
    rows = con.execute(
        f"""SELECT v FROM (SELECT DISTINCT trim(CAST({_q(col)} AS VARCHAR)) AS v FROM raw_data
            WHERE {_q(col)} IS NOT NULL) WHERE lower(v) NOT IN ({", ".join(_lit(t) for t in NULL_TOKENS)})
            LIMIT {SAMPLE_VALUES}"""
    ).fetchall()
    return [r[0] for r in rows]


def _date_name(name: str) -> bool:
    toks = set(name_tokens(name))
    return bool(toks & DATE_NAME_TOKENS) or name.lower().endswith(("date", "dt", "_at", "time"))


def choose_date_formats(values: Sequence[str]) -> Tuple[List[str], float, bool]:
    """Pick the strptime formats that parse the sample. Returns (formats, coverage, has_time)."""
    vals = [v for v in values if v]
    if not vals:
        return [], 0.0, False
    candidates = [f + t for f in DATE_FORMATS for t in TIME_SUFFIXES if not (t and f in ("%b-%Y", "%b-%y", "%b %Y", "%B %Y", "%B-%Y", "%Y-%m", "%m/%Y", "%m-%Y", "%Y%m%d"))]
    hits: Dict[str, set] = {}
    for fmt in candidates:
        ok = {i for i, v in enumerate(vals) if _try_date(v, fmt)}
        if ok:
            hits[fmt] = ok
    if not hits:
        return [], 0.0, False

    def family(fmt: str) -> str:
        base = fmt.split(" ")[0].split("T")[0]
        return "D" if base in _DAY_FIRST else "M" if base in _MONTH_FIRST else "-"

    best: Tuple[List[str], set] = ([], set())
    for lead in ("D", "M"):
        chosen: List[str] = []
        covered: set = set()
        pool = {f: s for f, s in hits.items() if family(f) in ("-", lead)}
        while pool and len(chosen) < 4:
            fmt, extra = max(pool.items(), key=lambda kv: (len(kv[1] - covered), family(kv[0]) == "D"))
            gain = extra - covered
            if not gain:
                break
            chosen.append(fmt)
            covered |= gain
            pool.pop(fmt)
        # Day-first wins ties (Indian and most non-US exports).
        if len(covered) > len(best[1]) or (len(covered) == len(best[1]) and lead == "D" and not best[0]):
            best = (chosen, covered)
    formats, covered = best
    has_time = any(("%H" in f or "%I" in f) for f in formats) and any(
        (d := _first_parse(vals[i], formats)) is not None and (d.hour or d.minute or d.second) for i in covered
    )
    return formats, len(covered) / len(vals), has_time


def _first_parse(v: str, formats: Sequence[str]) -> Optional[datetime]:
    for f in formats:
        d = _try_date(v, f)
        if d:
            return d
    return None


def _quarter_sql(col: str) -> str:
    v = f"upper(trim({_q(col)}))"
    return (
        f"CASE WHEN regexp_matches({v}, '^Q[1-4][ /-]*[0-9]{{4}}$') THEN make_date(CAST(regexp_extract({v}, '([0-9]{{4}})', 1) AS INTEGER), "
        f"(CAST(regexp_extract({v}, '^Q([1-4])', 1) AS INTEGER) - 1) * 3 + 1, 1) "
        f"WHEN regexp_matches({v}, '^[0-9]{{4}}[ /-]*Q[1-4]$') THEN make_date(CAST(regexp_extract({v}, '^([0-9]{{4}})', 1) AS INTEGER), "
        f"(CAST(regexp_extract({v}, 'Q([1-4])$', 1) AS INTEGER) - 1) * 3 + 1, 1) END"
    )


def _numeric_typed_date(con: duckdb.DuckDBPyConnection, col: str, ctype: str) -> Optional[Tuple[str, str]]:
    """Excel serial dates and Unix timestamps hiding in a numeric date-named column."""
    lo, hi, frac = con.execute(
        f"SELECT min({_q(col)}), max({_q(col)}), avg(CASE WHEN {_q(col)} = floor({_q(col)}) THEN 1 ELSE 0 END) FROM raw_data"
    ).fetchone()
    if lo is None:
        return None
    if 20000 <= lo and hi <= 80000:
        return (
            f"CAST(DATE '1899-12-30' + CAST(floor({_q(col)}) AS INTEGER) AS DATE)",
            "Excel serial numbers",
        )
    if 1e8 <= lo and hi <= 4e9:
        return f"to_timestamp(CAST({_q(col)} AS DOUBLE))", "Unix timestamps (seconds)"
    if 1e11 <= lo and hi <= 4e12:
        return f"to_timestamp(CAST({_q(col)} AS DOUBLE) / 1000.0)", "Unix timestamps (milliseconds)"
    if 19000101 <= lo and hi <= 21001231 and frac == 1:
        return f"TRY_STRPTIME(CAST(CAST({_q(col)} AS BIGINT) AS VARCHAR), '%Y%m%d')", "YYYYMMDD numbers"
    return None


def decide_column(con: duckdb.DuckDBPyConnection, col: str, display: str, ctype: str) -> Tuple[str, Optional[str]]:
    """Returns (SQL expression producing the clean column, note or None)."""
    qcol = _q(col)
    numeric_type = any(t in ctype.upper() for t in ("INT", "DOUBLE", "FLOAT", "DECIMAL", "REAL", "NUMERIC"))
    if numeric_type:
        if _date_name(display):
            conv = _numeric_typed_date(con, col, ctype)
            if conv:
                return conv[0], f"Read '{display}' as dates (they were stored as {conv[1]})."
        return qcol, None
    if "VARCHAR" not in ctype.upper() and "STRING" not in ctype.upper():
        return qcol, None

    values = _sample(con, col)
    if not values:
        return f"CAST(NULL AS VARCHAR)", None
    date_named = _date_name(display)

    def as_date() -> Optional[Tuple[str, str]]:
        formats, coverage, has_time = choose_date_formats(values)
        quarters = sum(1 for v in values if _QUARTER.match(v.strip()))
        if quarters / len(values) >= DATE_ACCEPT_RATIO:
            return f"CAST({_quarter_sql(col)} AS DATE)", f"Read '{display}' as quarters (Q1 = first day of the quarter)."
        if formats and coverage >= DATE_ACCEPT_RATIO:
            fmts = "[" + ", ".join(_lit(f) for f in formats) + "]"
            expr = f"TRY_STRPTIME(trim({qcol}), {fmts})"
            if not has_time:
                expr = f"CAST({expr} AS DATE)"
            pretty = formats[0].replace("%d", "DD").replace("%m", "MM").replace("%Y", "YYYY").replace("%y", "YY") \
                .replace("%b", "Mon").replace("%B", "Month").replace("%H", "hh").replace("%M", "mm").replace("%S", "ss")
            return expr, f"Read '{display}' as dates (format {pretty})."
        # ISO timestamps with zones / fractions
        iso_ok = sum(1 for v in values[:500] if _iso(v)) / min(len(values), 500)
        if iso_ok >= DATE_ACCEPT_RATIO:
            return f"TRY_CAST(trim({qcol}) AS TIMESTAMP)", f"Read '{display}' as timestamps."
        if date_named:
            nums = [parse_number(v) for v in values]
            if all(n is not None for n in nums) and nums and 20000 <= min(nums) and max(nums) <= 80000:
                return (
                    f"CAST(DATE '1899-12-30' + CAST(floor(TRY_CAST(trim({qcol}) AS DOUBLE)) AS INTEGER) AS DATE)",
                    f"Read '{display}' as dates (they were stored as Excel serial numbers).",
                )
        return None

    if date_named:
        d = as_date()
        if d:
            return d

    # Numbers written as text
    plain = [v for v in values if v]
    leading_zero = sum(1 for v in plain if re.match(r"^0\d", v) and "." not in v and "," not in v)
    if leading_zero / len(plain) <= 0.05:
        euro_votes = sum(1 for v in plain if _EURO_NUMBER.match(_CURRENCY_PY.sub("", v).strip("()-")))
        us_votes = sum(1 for v in plain if re.match(r"^-?\d{1,3}(,\d{2,3})+(\.\d+)?$|^-?\d+\.\d+$", _CURRENCY_PY.sub("", v).strip("()-")))
        euro = euro_votes > us_votes and euro_votes > 0
        parsed = [parse_number(v, euro=euro) for v in plain]
        ok = sum(1 for p in parsed if p is not None)
        if ok / len(plain) >= TYPE_ACCEPT_RATIO:
            pct = sum(1 for v in plain if v.strip().endswith("%")) / len(plain) >= 0.5
            expr = _number_sql(col, euro, pct)
            integral = all(p is None or float(p).is_integer() for p in parsed) and not pct
            if integral and all(abs(p) < 9e15 for p in parsed if p is not None):
                expr = f"CAST(round({expr}) AS BIGINT)"
            decorated = any(re.search(r"[^\d.\-+eE]", v) for v in plain)
            note = None
            if decorated:
                bits = []
                if any(_CURRENCY_PY.search(v.replace(" ", "")) for v in plain):
                    bits.append("currency symbols")
                if any("," in v for v in plain):
                    bits.append("thousand separators" if not euro else "European decimal commas")
                if any(v.startswith("(") for v in plain) or any(v.endswith("-") for v in plain):
                    bits.append("bracketed negatives")
                if pct:
                    bits.append("percent signs")
                note = f"Read '{display}' as numbers" + (f" (removed {', '.join(bits)})." if bits else ".")
            return _null_guard(col, expr), note

    if not date_named:
        d = as_date()
        if d:
            return d

    # Text is kept as typed (only blank cells become empty values) so the Data Quality
    # Copilot can still show and fix stray spaces or inconsistent spellings.
    return f"CASE WHEN trim({qcol}) = '' THEN NULL ELSE {qcol} END", None


def _iso(v: str) -> bool:
    try:
        pd.Timestamp(v)
        return bool(re.match(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}", v))
    except (ValueError, TypeError):
        return False


# --------------------------------------------------------------------------------------
# Row clean-up and derived measures
# --------------------------------------------------------------------------------------

def _drop_junk_rows(con: duckdb.DuckDBPyConnection, names: List[str], header_names: List[str], text_table: bool, notes: List[str]) -> None:
    cols = [r[0] for r in con.execute("DESCRIBE raw_data").fetchall()]
    before = con.execute("SELECT COUNT(*) FROM raw_data").fetchone()[0]
    empty = " AND ".join(f"coalesce(trim(CAST({_q(c)} AS VARCHAR)), '') = ''" for c in cols)
    conditions = [f"NOT ({empty})"]
    if text_table:
        lead = cols[:2]
        total = " OR ".join(f"regexp_matches(lower(coalesce(trim({_q(c)}), '')), {_lit(_TOTAL_ROW)})" for c in lead)
        conditions.append(f"NOT ({total})")
        if header_names and len(cols) >= 2:
            same = " AND ".join(
                f"coalesce(trim({_q(c)}), '') = {_lit(h)}" for c, h in zip(cols[:3], header_names[:3])
            )
            conditions.append(f"NOT ({same})")
    con.execute(f"CREATE TABLE raw_kept AS SELECT * FROM raw_data WHERE {' AND '.join(conditions)}")
    con.execute("DROP TABLE raw_data")
    con.execute("ALTER TABLE raw_kept RENAME TO raw_data")
    after = con.execute("SELECT COUNT(*) FROM raw_data").fetchone()[0]
    if after == 0:
        from app.core.errors import ValidationError

        raise ValidationError("The file has column headers but no data rows.")
    if before - after:
        notes.append(f"Removed {before - after:,} blank, repeated-header or TOTAL row(s).")
    # Drop columns that are entirely empty (trailing commas in exports)
    keep = []
    for c in cols:
        filled = con.execute(
            f"SELECT COUNT(*) FROM raw_data WHERE coalesce(trim(CAST({_q(c)} AS VARCHAR)), '') <> ''"
        ).fetchone()[0]
        if filled:
            keep.append(c)
    if len(keep) < len(cols):
        dropped = len(cols) - len(keep)
        con.execute(f"CREATE TABLE raw_kept AS SELECT {', '.join(_q(c) for c in keep)} FROM raw_data")
        con.execute("DROP TABLE raw_data")
        con.execute("ALTER TABLE raw_kept RENAME TO raw_data")
        notes.append(f"Removed {dropped} empty column(s).")


def _is_numeric_col(con: duckdb.DuckDBPyConnection, table: str, col: str) -> bool:
    t = [r[1] for r in con.execute(f"DESCRIBE {table}").fetchall() if r[0] == col]
    return bool(t) and any(x in t[0].upper() for x in ("INT", "DOUBLE", "FLOAT", "DECIMAL", "REAL", "NUMERIC"))


def add_derived_measures(con: duckdb.DuckDBPyConnection, table: str, notes: List[str]) -> None:
    """Line-item files (Online Retail, POS exports) carry quantity and unit price but no
    sales total. Revenue is then quantity x unit price; total cost is quantity x unit cost."""
    cols = [r[0] for r in con.execute(f"DESCRIBE {table}").fetchall()]
    numeric = [c for c in cols if _is_numeric_col(con, table, c)]

    def joined(c: str) -> str:
        return _joined(c)

    qty = next((c for c in numeric if set(name_tokens(c)) & QTY_TOKENS and not set(name_tokens(c)) & {"price", "cost", "rate"}), None)
    if qty is None:
        return
    price = next((c for c in numeric if joined(c) in UNIT_PRICE_NAMES or (set(name_tokens(c)) & {"price", "rate", "mrp"} and not set(name_tokens(c)) & {"cost", "purchase"})), None)
    has_revenue = any(
        set(name_tokens(c)) & REVENUE_NAME_TOKENS and c not in (price, qty) and not set(name_tokens(c)) & {"unit", "price", "rate"}
        for c in numeric
    )
    additions = []
    if price and not has_revenue:
        name = "revenue" if "revenue" not in cols else "line_revenue"
        additions.append(f"{_q(qty)} * {_q(price)} AS {_q(name)}")
        notes.append(f"No sales column found, so revenue was calculated as '{qty}' × '{price}'.")
    unit_cost = next((c for c in numeric if joined(c) in UNIT_COST_NAMES or (set(name_tokens(c)) >= {"unit", "cost"})), None)
    has_total_cost = any(
        set(name_tokens(c)) & COST_TOTAL_TOKENS and c != unit_cost and not set(name_tokens(c)) & {"unit", "per", "each"}
        for c in numeric
    )
    if unit_cost and not has_total_cost:
        name = "total_cost" if "total_cost" not in cols else "line_total_cost"
        additions.append(f"{_q(qty)} * {_q(unit_cost)} AS {_q(name)}")
        notes.append(f"Total cost was calculated as '{qty}' × '{unit_cost}'.")
    if additions:
        con.execute(f"CREATE TABLE {table}_d AS SELECT *, {', '.join(additions)} FROM {table}")
        con.execute(f"DROP TABLE {table}")
        con.execute(f"ALTER TABLE {table}_d RENAME TO {table}")


# --------------------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------------------

def load_clean_table(con: duckdb.DuckDBPyConnection, path: Path, sanitize) -> CleaningOutcome:
    """Loads `path` into DuckDB table `clean_data` with clean names and proper types.

    `sanitize` turns a list of raw names into (clean_names, mapping) and is passed in by the
    ingestion engine so naming rules stay in one place."""
    ext = path.suffix.lower()
    notes: List[str] = []
    text_table = ext in (".csv", ".tsv", ".txt", ".xlsx", ".xls")
    if ext in (".csv", ".tsv", ".txt"):
        display_names = _load_delimited(con, path, notes, ext)
    elif ext in (".xlsx", ".xls"):
        display_names = _load_excel(con, path, notes)
    else:
        display_names = _load_typed(con, path, ext)

    raw_cols = [r[0] for r in con.execute("DESCRIBE raw_data").fetchall()]
    display_of = dict(zip(raw_cols, display_names))
    _drop_junk_rows(con, raw_cols, display_names, text_table, notes)

    described = con.execute("DESCRIBE raw_data").fetchall()
    kept = [r[0] for r in described]
    clean_names, _ = sanitize([display_of.get(c, c) for c in kept])
    projections = []
    for (col, ctype, *_), clean in zip(described, clean_names):
        expr, note = decide_column(con, col, display_of.get(col, col), ctype)
        projections.append(f"{expr} AS {_q(clean)}")
        if note:
            notes.append(note)
    con.execute(f"CREATE TABLE clean_data AS SELECT {', '.join(projections)} FROM raw_data")
    con.execute("DROP TABLE raw_data")

    before_cols = list(clean_names)
    add_derived_measures(con, "clean_data", notes)
    final_cols = [r[0] for r in con.execute("DESCRIBE clean_data").fetchall()]
    originals = [display_of.get(c, c) for c in kept] + [c for c in final_cols if c not in before_cols]
    return CleaningOutcome(
        columns=[CleanColumn(original_name=o, clean_name=c) for o, c in zip(originals, final_cols)],
        notes=notes,
    )

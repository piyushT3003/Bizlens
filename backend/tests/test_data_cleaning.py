"""Real-world upload handling: encodings, delimiters, report layouts, text amounts and dates."""

from datetime import date
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from app.services.data_cleaning import (
    choose_date_formats,
    find_header_row,
    load_clean_table,
    parse_number,
)
from app.services.ingestion import IngestionEngine, deduplicate_column_names


def _load(path: Path):
    con = duckdb.connect(":memory:")
    outcome = load_clean_table(con, path, deduplicate_column_names)
    df = con.execute("SELECT * FROM clean_data").df()
    types = {r[0]: r[1] for r in con.execute("DESCRIBE clean_data").fetchall()}
    con.close()
    return df, types, outcome


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("₹1,23,456.50", 123456.5),
        ("Rs. 4,500", 4500.0),
        ("$1,200.50", 1200.5),
        ("(1,200)", -1200.0),
        ("1200-", -1200.0),
        ("12%", 0.12),
        ("USD 99", 99.0),
        ("", None),
        ("N/A", None),
        ("abc", None),
    ],
)
def test_parse_number(raw, expected):
    assert parse_number(raw) == expected


def test_parse_number_european():
    assert parse_number("1.234,56", euro=True) == 1234.56


def test_day_first_vs_month_first_dates():
    fmts, cov, _ = choose_date_formats(["31/01/2024", "05/02/2024", "15/03/2024"])
    assert fmts[0] == "%d/%m/%Y" and cov == 1.0
    fmts, cov, _ = choose_date_formats(["01/31/2024", "02/05/2024", "03/15/2024"])
    assert fmts[0] == "%m/%d/%Y" and cov == 1.0
    fmts, _, _ = choose_date_formats(["Jan-2024", "Feb-2024"])
    assert fmts == ["%b-%Y"]


def test_header_row_found_below_title_lines():
    rows = [["ACME Sales Register", "", ""], ["Generated 01/01/2025", "", ""], ["", "", ""],
            ["Date", "Region", "Sales"], ["2024-01-01", "North", "100"]]
    assert find_header_row(rows) == 3
    assert find_header_row([["1", "2", "3"], ["4", "5", "6"]]) is None


def test_indian_rupee_csv_with_day_first_dates(tmp_path):
    p = tmp_path / "in.csv"
    p.write_text(
        "Invoice Date,State,Net Amount\n"
        "31/01/2024,Karnataka,\"₹1,23,456.00\"\n"
        "01/02/2024,Maharashtra,\"Rs. 4,500\"\n",
        encoding="utf-8",
    )
    df, types, outcome = _load(p)
    assert types["invoice_date"] == "DATE"
    assert df["invoice_date"].tolist() == [pd.Timestamp("2024-01-31"), pd.Timestamp("2024-02-01")] or \
        [d if isinstance(d, date) else d.date() for d in df["invoice_date"]] == [date(2024, 1, 31), date(2024, 2, 1)]
    assert df["net_amount"].sum() == 127956
    assert any("currency symbols" in n for n in outcome.notes)


def test_latin1_semicolon_with_accented_headers(tmp_path):
    p = tmp_path / "es.csv"
    p.write_bytes("Fecha;Región;Ventas\n2024-01-01;Norté;1.234,50\n2024-01-02;Sur;99,00\n".encode("latin-1"))
    df, types, outcome = _load(p)
    assert list(df.columns) == ["fecha", "region", "ventas"]
    assert df["region"].tolist() == ["Norté", "Sur"]
    assert df["ventas"].sum() == pytest.approx(1333.5)
    assert any("encoding" in n for n in outcome.notes)


def test_utf16_and_pipe_delimited(tmp_path):
    p = tmp_path / "u16.txt"
    p.write_text("date|sales\n2024-01-01|10\n2024-01-02|20\n", encoding="utf-16")
    df, types, _ = _load(p)
    assert df["sales"].sum() == 30


def test_messy_report_rows_are_removed(tmp_path):
    p = tmp_path / "messy.csv"
    p.write_text(
        "Date,Region,Sales\n"
        "2024-01-01,North,\"1,000\"\n"
        ",,\n"
        "Date,Region,Sales\n"
        "2024-01-02,South,(200)\n"
        "TOTAL,,800\n",
        encoding="utf-8",
    )
    df, types, outcome = _load(p)
    assert len(df) == 2
    assert df["sales"].sum() == 800
    assert any("TOTAL" in n for n in outcome.notes)


def test_excel_serial_dates_and_quarters(tmp_path):
    p = tmp_path / "serial.csv"
    p.write_text("Txn Date,Quarter,Amount\n45292,Q1 2024,10\n45323,Q2 2024,20\n", encoding="utf-8-sig")
    df, types, _ = _load(p)
    assert types["txn_date"] == "DATE" and types["quarter"] == "DATE"
    assert str(df["txn_date"].iloc[0])[:10] == "2024-01-01"
    assert str(df["quarter"].iloc[1])[:10] == "2024-04-01"


def test_codes_with_leading_zeros_stay_text(tmp_path):
    p = tmp_path / "codes.csv"
    p.write_text("pincode,sales\n011001,5\n060001,6\n411001,7\n", encoding="utf-8")
    _, types, _ = _load(p)
    assert types["pincode"] == "VARCHAR"


def test_revenue_derived_from_quantity_and_unit_price(tmp_path):
    p = tmp_path / "retail.csv"
    p.write_text("InvoiceDate,Quantity,UnitPrice,UnitCost\n2024-01-01,2,10.5,4\n2024-01-02,3,2,1\n", encoding="utf-8")
    df, _, outcome = _load(p)
    assert df["revenue"].sum() == pytest.approx(27.0)
    assert df["total_cost"].sum() == pytest.approx(11.0)
    assert any("quantity" in n.lower() for n in outcome.notes)


def test_excel_title_rows_and_data_sheet_choice(tmp_path):
    p = tmp_path / "book.xlsx"
    data = pd.DataFrame({"Date": pd.date_range("2024-01-01", periods=5), "Total Sales": [1, 2, 3, 4, 5]})
    with pd.ExcelWriter(p) as w:
        pd.DataFrame({"note": ["cover"]}).to_excel(w, sheet_name="Cover", index=False)
        pd.DataFrame([["Company report"]]).to_excel(w, sheet_name="Data", index=False, header=False)
        data.to_excel(w, sheet_name="Data", index=False, startrow=2)
    df, types, outcome = _load(p)
    assert list(df.columns) == ["date", "total_sales"]
    assert types["date"] == "DATE" and df["total_sales"].sum() == 15


def test_ingestion_reports_notes_and_rejects_header_only(tmp_path):
    engine = IngestionEngine(storage_root=str(tmp_path))
    good = tmp_path / "ok.csv"
    good.write_text("date;sales\n2024-01-01;\"1.000,00\"\n", encoding="utf-8")
    res = engine.ingest_file(good, "ds1")
    assert res.row_count == 1 and res.cleaning_notes
    empty = tmp_path / "empty.csv"
    empty.write_text("date,sales\n", encoding="utf-8")
    from app.core.errors import BizLensError

    with pytest.raises(BizLensError):
        engine.ingest_file(empty, "ds2")

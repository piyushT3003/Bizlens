"""Wrong datasets must be rejected, and panels must never show invented numbers.

Covers:
1. Column role inference does not turn arbitrary numbers (roll numbers, temperatures) into revenue.
2. Uploading a file with no sales/revenue column is rejected with DATASET_UNSUITABLE.
3. A dataset missing what one panel needs makes only that panel refuse (with a clear reason).
4. What-If baselines are summed from the dataset itself, never from preset constants.
"""

import io
import random

import pandas as pd

from app.services.dataset_suitability import assess


def _csv(rows, header):
    buf = io.StringIO()
    pd.DataFrame(rows, columns=header).to_csv(buf, index=False)
    return buf.getvalue().encode("utf-8")


def _upload(client, name, content):
    return client.post("/api/v1/datasets/upload", files={"file": (name, io.BytesIO(content), "text/csv")})


def _sales_rows(n=60, with_cost=True, with_date=True):
    random.seed(7)
    rows = []
    for i in range(n):
        qty = random.randint(1, 9)
        sales = qty * random.choice([199, 499, 999])
        row = []
        if with_date:
            row.append(f"2024-{(i % 12) + 1:02d}-{(i % 27) + 1:02d}")
        row += [random.choice(["North", "South"]), qty, sales]
        if with_cost:
            row.append(round(sales * 0.6, 2))
        rows.append(row)
    header = (["order_date"] if with_date else []) + ["region", "quantity", "sales"] + (["cost"] if with_cost else [])
    return rows, header


def test_students_marks_file_is_rejected(client):
    rows = [[f"Student {i}", 1000 + i, random.randint(30, 100), random.choice("ABCD")] for i in range(50)]
    res = _upload(client, "students.csv", _csv(rows, ["student_name", "roll_no", "marks_math", "grade"]))
    assert res.status_code == 422
    body = res.json()["error"]
    assert body["code"] == "DATASET_UNSUITABLE"
    assert "revenue" in body["message"].lower()


def test_weather_file_is_rejected(client):
    rows = [[f"2024-01-{(i % 28) + 1:02d}", "Pune", round(20 + i * 0.1, 1), 50 + i % 40] for i in range(60)]
    res = _upload(client, "weather.csv", _csv(rows, ["date", "city", "temperature_c", "humidity_pct"]))
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "DATASET_UNSUITABLE"


def test_full_sales_file_is_ready_everywhere(client):
    rows, header = _sales_rows()
    res = _upload(client, "sales.csv", _csv(rows, header))
    assert res.status_code == 201
    suit = res.json()["suitability"]
    assert suit["level"] == "ready"
    assert all(suit["capabilities"].values())


def test_missing_cost_only_blocks_what_if(client):
    rows, header = _sales_rows(with_cost=False)
    res = _upload(client, "sales_no_cost.csv", _csv(rows, header))
    assert res.status_code == 201
    ds = res.json()
    assert ds["suitability"]["level"] == "limited"
    assert ds["suitability"]["capabilities"]["what_if"] is False
    assert ds["suitability"]["capabilities"]["dashboard"] is True

    sim = client.post("/api/v1/scenarios/simulate", json={"dataset_id": ds["id"], "drivers": {"price_pct": 10}})
    assert sim.status_code == 422
    assert sim.json()["error"]["code"] == "DATASET_UNSUITABLE"
    assert "cost or profit" in sim.json()["error"]["message"]

    q = client.post("/api/v1/analytics/query", json={"dataset_id": ds["id"]})
    assert q.status_code == 200


def test_missing_date_blocks_forecast(client):
    rows, header = _sales_rows(with_date=False)
    res = _upload(client, "sales_no_date.csv", _csv(rows, header))
    ds = res.json()
    fc = client.get(f"/api/v1/forecasting/observatory/{ds['id']}")
    assert fc.status_code == 422
    assert "date" in fc.json()["error"]["message"]


def test_what_if_baseline_comes_from_the_data(client):
    rows, header = _sales_rows()
    ds = _upload(client, "sales.csv", _csv(rows, header)).json()
    sim = client.post("/api/v1/scenarios/simulate", json={"dataset_id": ds["id"], "drivers": {"price_pct": 0}})
    assert sim.status_code == 200
    base = sim.json()["baseline_metrics"]
    assert base["revenue"] == sum(r[3] for r in rows)
    assert round(base["cogs"], 2) == round(sum(r[4] for r in rows), 2)
    assert base["volume_units"] == sum(r[2] for r in rows)


def test_assess_rules():
    mapping = {"sales": {"role": "revenue", "data_type": "DOUBLE"}, "d": {"role": "date", "data_type": "DATE"}}
    out = assess(mapping, 100)
    assert out["usable"] and out["capabilities"]["forecast"] and not out["capabilities"]["what_if"]
    assert assess(mapping, 1)["usable"] is False
    assert assess({"name": {"role": "text", "data_type": "VARCHAR"}}, 100)["level"] == "unusable"
    # revenue role on a text column does not count
    assert assess({"sales": {"role": "revenue", "data_type": "VARCHAR"}}, 100)["usable"] is False


def test_preview_handles_blank_integer_cells(client):
    """Blank cells in whole-number columns used to crash the Data preview (500)."""
    content = b"order_date,region,units,sales\n2024-01-01,North,3,300\n2024-01-02,South,,450\n2024-01-03,East,5,500\n"
    ds = _upload(client, "blanks.csv", content).json()
    res = client.get(f"/api/v1/datasets/{ds['id']}/preview")
    assert res.status_code == 200
    rows = res.json()["rows"]
    assert len(rows) == 3

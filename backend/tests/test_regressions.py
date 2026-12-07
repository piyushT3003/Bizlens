"""Regression tests for bugs found during full-project testing (Dec 2026)."""

import io

from fastapi.testclient import TestClient


def _upload(client, rows, header, name="r.csv"):
    body = ",".join(header) + "\n" + "\n".join(",".join(str(x) for x in r) for r in rows) + "\n"
    return client.post("/api/v1/datasets/upload", files={"file": (name, io.BytesIO(body.encode()), "text/csv")}).json()


def _rows():
    rows = []
    for i in range(48):
        m = (i % 12) + 1
        rows.append([f"2024-{m:02d}-{(i % 27) + 1:02d}", ["north", "SOUTH", " east "][i % 3], ["Electronics", "Apparel"][i % 2], 1 + i % 4, 100 * (1 + i % 5), 60 * (1 + i % 5)])
    return rows


HEADER = ["order_date", "region", "category", "quantity", "sales", "cost"]


def test_title_case_transformation_works(client):
    """'Standardize categories -> Title Case' used INITCAP, which DuckDB doesn't have (500 error)."""
    ds = _upload(client, _rows(), HEADER)
    res = client.post(
        f"/api/v1/datasets/{ds['id']}/transform/preview",
        json={"type": "standardize_categories", "parameters": {"column": "region", "case_rule": "title"}},
    )
    assert res.status_code == 200, res.text
    after = {row.get("region") for row in res.json().get("after_sample", res.json().get("sample_after", []))} if isinstance(res.json(), dict) else set()
    assert not (after & {"north", "SOUTH"})


def test_unexpected_errors_return_json_envelope():
    """Unhandled errors must come back as the standard JSON error, not a dropped connection."""
    from fastapi import FastAPI
    from app.main import RequestIdAndSecurityHeadersMiddleware

    mini = FastAPI()
    mini.add_middleware(RequestIdAndSecurityHeadersMiddleware)

    @mini.get("/boom")
    def boom():
        raise RuntimeError("boom")

    with TestClient(mini, raise_server_exceptions=False) as c:
        r = c.get("/boom")
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "INTERNAL"


def test_ask_answers_trend_and_named_comparison(client):
    """Without Gemini, trend and 'A vs B' questions used to return only the overall total."""
    ds = _upload(client, _rows(), HEADER)
    r = client.post("/api/v1/chat/ask", json={"query": "Show the monthly revenue trend", "dataset_id": ds["id"], "context_mode": "current_dataset"})
    assert r.status_code == 200
    text = " ".join(b["content"] for b in r.json()["blocks"])
    assert "Monthly revenue" in text and "2024-12" in text

    r = client.post("/api/v1/chat/ask", json={"query": "Compare Electronics vs Apparel", "dataset_id": ds["id"], "context_mode": "current_dataset"})
    text = " ".join(b["content"] for b in r.json()["blocks"])
    assert "Electronics" in text and "Apparel" in text and "more revenue than" in text

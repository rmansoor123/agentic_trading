"""Task 11: expose the current criteria (read-only)."""
from fastapi.testclient import TestClient

from demo_data import generate_demo_store
from app import create_app


def test_criteria_endpoint(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    c = TestClient(create_app(str(tmp_path)))
    r = c.get("/api/criteria")
    assert r.status_code == 200
    body = r.json()
    assert body["momentum"]["lookback"] == 252
    assert body["momentum"]["skip"] == 21
    assert body["target_r"] == 2.0
    assert body["risk_per_trade"] == 0.01
    assert "filters" in body

"""Intraday API endpoints via TestClient (replay mode)."""
from fastapi.testclient import TestClient

from demo_data import generate_demo_store
from app import create_app


def test_intraday_endpoints(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    c = TestClient(create_app(str(tmp_path)))

    r = c.post("/api/intraday/start", json={"source": "replay", "watchlist": ["AAPL"]})
    assert r.status_code == 200
    assert r.json()["watchlist"] == ["AAPL"]

    assert c.get("/api/intraday/status").json()["running"] in (True, False)
    assert c.get("/api/intraday/watchlist").json()["watchlist"] == ["AAPL"]

    c.post("/api/intraday/watchlist", json={"add": ["MSFT"]})
    assert "MSFT" in c.get("/api/intraday/watchlist").json()["watchlist"]

    assert c.post("/api/intraday/stop").status_code == 200
    assert isinstance(c.get("/api/intraday/leads").json(), list)
    assert c.post("/api/intraday/purge").json()["purged"] is True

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

    nb = c.get("/api/intraday/netbuy").json()
    assert set(nb) >= {"AAPL"} and {"buy", "sell", "net", "ratio", "points"} <= set(nb["AAPL"])

    assert c.post("/api/intraday/stop").status_code == 200
    assert isinstance(c.get("/api/intraday/leads").json(), list)
    assert c.post("/api/intraday/purge").json()["purged"] is True


def test_watchlist_is_saved_capped_and_survives_a_restart(tmp_path):
    from fastapi.testclient import TestClient
    from app import create_app
    c = TestClient(create_app(str(tmp_path)))
    saved = c.get("/api/intraday/watchlist").json()
    assert saved["watchlist_cap"] == 50 and len(saved["saved_watchlist"]) == 46   # the seed
    r = c.post("/api/intraday/watchlist", json={"add": ["COST", "LLY"], "remove": ["VTI"]})
    assert r.status_code == 200 and "COST" in r.json()["watchlist"] and "VTI" not in r.json()["watchlist"]
    r = c.post("/api/intraday/watchlist", json={"add": ["A1", "A2", "A3", "A4", "A5"]})
    assert r.status_code == 422 and "capped at 50" in r.json()["detail"]
    again = TestClient(create_app(str(tmp_path))).get("/api/intraday/watchlist").json()
    assert len(again["watchlist"]) == 47 and "LLY" in again["watchlist"]


def test_movers_endpoint_empty_without_polls(tmp_path):
    from fastapi.testclient import TestClient
    from app import create_app
    r = TestClient(create_app(str(tmp_path))).get("/api/live/movers")
    assert r.status_code == 200
    assert r.json()["n_fresh"] == 0 and r.json()["top_up"] == []

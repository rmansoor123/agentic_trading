import json

from fastapi.testclient import TestClient

from app import create_app


def test_movers_are_served_or_reported_missing(tmp_path):
    c = TestClient(create_app(data_dir=str(tmp_path)))
    assert c.get("/api/movers").json() == {"available": False}
    (tmp_path / "movers.json").write_text(json.dumps({"as_of": "2026-12-24", "moves": []}))
    assert c.get("/api/movers").json() == {"available": True, "as_of": "2026-12-24", "moves": []}


def test_every_strategy_is_complete_and_graded(tmp_path):
    d = TestClient(create_app(data_dir=str(tmp_path))).get("/api/library").json()
    rows = [s for g in d["groups"] for s in g["strategies"]]
    assert d["count"] == len(rows) == len({s["name"] for s in rows}) and len(rows) >= 60
    assert all(all(s.values()) and s["status"] in d["status"] for s in rows)

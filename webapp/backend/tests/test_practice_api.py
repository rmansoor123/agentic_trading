import json

from fastapi.testclient import TestClient

from app import create_app


def test_practice_trades_and_the_shortable_note(tmp_path):
    c = TestClient(create_app(data_dir=str(tmp_path)))
    assert c.get("/api/practice").json() == {"available": False}
    t = {"track": "strongest", "as_of": "2026-12-24", "ticker": "A", "name": "A", "rank": 1, "status": "waiting", "ret": None, "vs_spy": None}
    (tmp_path / "practice.json").write_text(json.dumps({"updated": "x", "trades": [t]}))
    assert c.get("/api/practice").json()["tracks"][0]["trades"][0]["can_short"] is None
    for v in (True, False, None):
        assert c.post("/api/practice/borrow", json={"as_of": "2026-12-24", "ticker": "A", "can_short": v}).json() == {"saved": True}
        assert c.get("/api/practice").json()["tracks"][0]["trades"][0]["can_short"] is v


def test_the_practice_plans(tmp_path):
    c = TestClient(create_app(data_dir=str(tmp_path)))
    assert c.get("/api/practice/plans").json() == {"available": False}
    t = {"track": "pairs", "as_of": "2026-12-24", "buy": "SMH", "short": "XLK", "status": "waiting", "ret": None, "vs_spy": None}
    (tmp_path / "practice_plans.json").write_text(json.dumps({"updated": "x", "as_of": "2026-12-24", "trades": [t]}))
    d = c.get("/api/practice/plans").json()
    assert [x["totals"]["waiting"] for x in d["tracks"]] == [0, 1]


def test_the_built_in_screens(tmp_path):
    c = TestClient(create_app(data_dir=str(tmp_path)))
    assert c.get("/api/screens").json() == {"available": False}
    assert c.get("/api/themes").json() == {"available": False}
    assert c.get("/api/portfolio").json() == {"available": False}
    (tmp_path / "screens.json").write_text(json.dumps({"as_of": "2026-12-24", "screens": [], "rows": {}}))
    assert c.get("/api/screens").json()["available"] is True

import json

from fastapi.testclient import TestClient

from app import create_app


def test_practice_trades_and_the_shortable_note(tmp_path):
    c = TestClient(create_app(data_dir=str(tmp_path)))
    assert c.get("/api/practice").json() == {"available": False}
    t = {"track": "strongest", "as_of": "2026-12-24", "ticker": "A", "name": "A", "rank": 1, "status": "waiting", "ret": None, "vs_spy": None}
    (tmp_path / "practice.json").write_text(json.dumps({"updated": "x", "trades": [t]}))
    assert c.get("/api/practice").json()["tracks"][1]["trades"][0]["can_short"] is None
    for v in (True, False, None):
        assert c.post("/api/practice/borrow", json={"as_of": "2026-12-24", "ticker": "A", "can_short": v}).json() == {"saved": True}
        assert c.get("/api/practice").json()["tracks"][1]["trades"][0]["can_short"] is v


def test_the_home_page_shows_buys_only_from_the_same_day(tmp_path):
    c = TestClient(create_app(data_dir=str(tmp_path)))
    (tmp_path / "focus.json").write_text(json.dumps({"as_of": "2026-12-24", "leads": []}))
    assert c.get("/api/focus").json()["buys"] == []
    for day, n in (("2026-12-23", 0), ("2026-12-24", 1)):
        (tmp_path / "practice_buys.json").write_text(json.dumps({"as_of": day, "leads": [{"ticker": "A"}]}))
        assert len(c.get("/api/focus").json()["buys"]) == n

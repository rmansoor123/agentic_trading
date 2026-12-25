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

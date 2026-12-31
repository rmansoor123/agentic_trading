import json

from fastapi.testclient import TestClient


def test_system_with_and_without_a_build(tmp_path):
    import app as web
    c = TestClient(web.create_app(str(tmp_path)))
    d = c.get("/api/system").json()
    assert d["available"] is False and len(d["rulebook"]["strategies"]) == 103
    (tmp_path / "system.json").write_text(json.dumps({"as_of": "2026-12-30", "book": [{"ticker": "A"}]}))
    d = c.get("/api/system").json()
    assert d["available"] and d["book"] == [{"ticker": "A"}] and d["rulebook"]["personas"][0]["key"] == "scalper"


def test_waves_with_and_without_a_build(tmp_path):
    import app as web
    c = TestClient(web.create_app(str(tmp_path)))
    assert c.get("/api/waves").json() == {"available": False}
    (tmp_path / "waves.json").write_text(json.dumps({"as_of": "2026-12-30", "stocks": []}))
    assert c.get("/api/waves").json() == {"available": True, "as_of": "2026-12-30", "stocks": []}

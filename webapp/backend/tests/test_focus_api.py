import json

from fastapi.testclient import TestClient

from app import create_app


def test_focus_is_served_or_reported_missing(tmp_path):
    c = TestClient(create_app(data_dir=str(tmp_path)))
    assert c.get("/api/focus").json() == {"available": False}
    (tmp_path / "focus.json").write_text(json.dumps({"as_of": "2026-12-24", "leads": []}))
    assert c.get("/api/focus").json() == {"available": True, "as_of": "2026-12-24", "leads": []}

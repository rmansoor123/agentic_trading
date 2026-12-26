import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app import create_app                    # noqa: E402
from demo_data import generate_demo_store    # noqa: E402
from fastapi.testclient import TestClient    # noqa: E402


def test_morning_is_served_or_reported_missing(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    c = TestClient(create_app(str(tmp_path)))
    assert c.get("/api/morning").json() == {"available": False}
    (tmp_path / "morning.json").write_text(json.dumps({"today": "2026-12-28", "news": None}))
    assert c.get("/api/morning").json() == {"available": True, "today": "2026-12-28", "news": None}

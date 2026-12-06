import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient    # noqa: E402
from demo_data import generate_demo_store    # noqa: E402
from app import create_app                    # noqa: E402


def test_ideas_round_trip(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    c = TestClient(create_app(str(tmp_path)))
    assert "Trending" in [b["name"] for b in c.get("/api/ideas/buckets").json()]
    r = c.post("/api/ideas", json={"ticker": "aapl", "direction": "short", "bucket": "Trending",
                                   "note": "fade"})
    assert r.status_code == 200 and r.json()["ticker"] == "AAPL"
    idea_id = r.json()["id"]
    assert [i["id"] for i in c.get("/api/ideas").json()] == [idea_id]
    assert c.get("/api/ideas", params={"direction": "long"}).json() == []
    sc = c.get("/api/ideas/scorecard", params={"first_only": "true"}).json()
    assert sc["first_only"] is True and sc["ideas"] == 1
    assert c.delete(f"/api/ideas/{idea_id}").status_code == 200
    assert c.get("/api/ideas").json() == []


def test_ideas_bad_input_is_422(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    c = TestClient(create_app(str(tmp_path)))
    assert c.post("/api/ideas", json={"ticker": "ZZZZ", "direction": "long",
                                      "bucket": "Trending"}).status_code == 422
    assert c.post("/api/ideas/buckets", json={"name": "Trending"}).status_code == 422
    assert c.delete("/api/ideas/999").status_code == 422


def test_add_bucket(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    c = TestClient(create_app(str(tmp_path)))
    assert c.post("/api/ideas/buckets", json={"name": "Earnings"}).status_code == 200
    assert c.get("/api/ideas/buckets").json()[-1]["name"] == "Earnings"

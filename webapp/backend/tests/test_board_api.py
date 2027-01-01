"""The opportunity board and the engine study: absent files are said to be absent, present ones come with their evidence."""
import json

from fastapi.testclient import TestClient

from app import create_app


def test_board_without_a_file_says_so(tmp_path):
    assert TestClient(create_app(data_dir=str(tmp_path))).get("/api/board").json() == {"available": False}


def test_board_comes_with_the_evidence_of_its_categories(tmp_path):
    (tmp_path / "opportunity").mkdir()
    (tmp_path / "opportunity/board.json").write_text(json.dumps({"as_of": "2026-12-31", "rows": []}))
    d = TestClient(create_app(data_dir=str(tmp_path))).get("/api/board").json()
    assert d["available"] and d["as_of"] == "2026-12-31" and len(d["evidence"]) == 26
    assert not any(v["proven"] for v in d["evidence"].values())              # nothing is validated by the study


def test_engine_study(tmp_path):
    r = TestClient(create_app(data_dir=str(tmp_path))).get("/api/lab/engines")
    assert r.status_code == 200 and len(r.json()["claims"]) == 12

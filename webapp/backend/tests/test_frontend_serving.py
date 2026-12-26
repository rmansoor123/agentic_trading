"""The backend serves the built frontend: files, SPA fallback, and API paths untouched."""
import pytest
from fastapi.testclient import TestClient

from app import create_app


@pytest.fixture
def client(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>")
    (dist / "assets" / "main.js").write_text("console.log(1)")
    (tmp_path / "secret.txt").write_text("no")
    return TestClient(create_app(str(tmp_path / "data"), dist_dir=str(dist)))


def test_serves_index_and_assets(client):
    assert client.get("/").text == "<html>app</html>"
    assert client.get("/assets/main.js").text == "console.log(1)"


def test_client_routes_fall_back_to_index(client):
    r = client.get("/live")
    assert r.status_code == 200 and r.text == "<html>app</html>"


def test_unknown_api_paths_stay_404(client):
    assert client.get("/api/does-not-exist").status_code == 404


def test_no_files_outside_dist(client):
    assert "no" != client.get("/../secret.txt").text
    assert client.get("/%2e%2e/secret.txt").text == "<html>app</html>"


def test_without_a_build_nothing_is_served(tmp_path):
    c = TestClient(create_app(str(tmp_path / "data"), dist_dir=str(tmp_path / "missing")))
    assert c.get("/").status_code == 404


def test_briefing_endpoint_reads_the_precomputed_file(tmp_path):
    import json
    d = tmp_path / "data"
    d.mkdir()
    c = TestClient(create_app(str(d), dist_dir=str(tmp_path / "missing")))
    assert c.get("/api/briefing").json() == {"available": False}
    (d / "briefing.json").write_text(json.dumps({"today": "2026-12-22", "priced": 3}))
    assert c.get("/api/briefing").json() == {"available": True, "today": "2026-12-22", "priced": 3}


def test_data_health_endpoint(tmp_path):
    import json
    d = tmp_path / "data"
    (d / "health").mkdir(parents=True)
    c = TestClient(create_app(str(d), dist_dir=str(tmp_path / "missing")))
    assert c.get("/api/data-health").json() == {"status": "unknown", "findings": []}
    (d / "health" / "latest.json").write_text(json.dumps({"status": "critical", "findings": [{"column": "rsi"}]}))
    assert c.get("/api/data-health").json()["status"] == "critical"


def test_options_status_endpoint(tmp_path):
    c = TestClient(create_app(str(tmp_path / "data"), dist_dir=str(tmp_path / "missing")))
    assert c.get("/api/options/status").json() == {"last": None, "missed": []}


def test_jobs_endpoint(tmp_path):
    c = TestClient(create_app(str(tmp_path / "data"), dist_dir=str(tmp_path / "missing")))
    r = c.get("/api/jobs").json()
    assert {"checked_at", "problems", "jobs"} <= set(r) and len(r["jobs"]) == 10

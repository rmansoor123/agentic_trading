import json

from fastapi.testclient import TestClient


def client(tmp_path):
    import app as web
    return TestClient(web.create_app(str(tmp_path)))


def test_nothing_built_yet(tmp_path):
    c = client(tmp_path)
    assert c.get("/api/intel").json() == {"available": False}
    assert c.get("/api/lab/opportunities").json()["available"] is False
    assert c.post("/api/lab/opportunities", json={"spec": {}}).status_code == 404


def test_predictions_and_factor_study(tmp_path):
    c = client(tmp_path)
    assert c.get("/api/predictions").json() == {"available": False}
    (tmp_path / "opportunity").mkdir()
    (tmp_path / "opportunity/quant.json").write_text(json.dumps({"as_of": "2026-12-30", "lists": [], "abstains": True}))
    assert c.get("/api/predictions").json() == {"available": True, "as_of": "2026-12-30", "lists": [], "abstains": True}
    d = c.get("/api/lab/factors").json()
    assert d["available"] and len(d["hypotheses"]) == 8 and {r["h"] for r in d["scores"]} == {5, 10, 21, 42, 63} and set(d["waves"]) == {"5", "10", "21", "42", "63"}


def test_evening_and_lab(tmp_path):
    from test_intel import trades
    root = tmp_path / "opportunity"
    (root / "lab").mkdir(parents=True)
    (root / "intel.json").write_text(json.dumps({"as_of": "2026-12-30", "rows": []}))
    trades().to_parquet(root / "lab/medium.parquet")
    c = client(tmp_path)
    d = c.get("/api/intel").json()
    assert d["available"] and d["study"]["setups"] and "ranking" not in d["study"]["setups"][0]
    r = c.post("/api/lab/opportunities", json={"spec": {"kinds": ["trend"]}}).json()
    assert r["learn"]["trades"] > 50 and "check" not in r
    assert "check" in c.post("/api/lab/opportunities", json={"spec": {"kinds": ["trend"]}, "check": True}).json()
    assert c.post("/api/lab/opportunities", json={"spec": {"kinds": []}}).status_code == 400
    runs = c.get("/api/lab/opportunities").json()["runs"]
    assert len(runs) == 1 and runs[0]["checked"]                                          # one mix, shown once, with the later years open

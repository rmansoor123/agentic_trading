import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fastapi.testclient import TestClient
from demo_data import generate_demo_store
from app import create_app


def test_scored_leads_endpoint(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    c = TestClient(create_app(str(tmp_path)))
    r = c.get("/api/leads", params={"top_n": 3})
    assert r.status_code == 200
    body = r.json()
    assert "leads" in body and "total_matches" in body
    for L in body["leads"]:
        assert "composite_score" in L and "confidence" in L and "top_contributors" in L
    assert c.get("/api/scoring/config").status_code == 200


def test_direction_buy_filter(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    c = TestClient(create_app(str(tmp_path)))
    r = c.get("/api/leads", params={"direction": "buy", "top_n": 10})
    assert r.status_code == 200
    body = r.json()
    assert all(L["direction"] == "BUY" for L in body["leads"])


def test_direction_sell_filter(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    c = TestClient(create_app(str(tmp_path)))
    r = c.get("/api/leads", params={"direction": "sell", "top_n": 10})
    assert r.status_code == 200
    body = r.json()
    assert all(L["direction"] == "SELL" for L in body["leads"])


def test_direction_all_returns_both(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    c = TestClient(create_app(str(tmp_path)))
    r = c.get("/api/leads", params={"direction": "all", "top_n": 10})
    assert r.status_code == 200
    body = r.json()
    directions = {L["direction"] for L in body["leads"]}
    # with 10 demo tickers there should be both buys and sells
    assert len(directions) == 2


def test_scoring_config_endpoint(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    c = TestClient(create_app(str(tmp_path)))
    r = c.get("/api/scoring/config")
    assert r.status_code == 200
    assert isinstance(r.json(), dict)


def test_scoring_precompute_endpoint(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    c = TestClient(create_app(str(tmp_path)))
    r = c.post("/api/scoring/precompute")
    assert r.status_code == 200
    assert "count" in r.json()
    assert r.json()["count"] > 0


class TestGlossaryCoversEveryMetric:
    """The glossary must not drift from what the nightly computes.

    `ret_2d` was computed for days without an entry, which is the exact failure the
    page exists to prevent — a reader would see 50 of 51 metrics and never know.
    """

    def test_every_horizon_declared_metric_is_documented(self):
        import sys, os
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
        from glossary_docs import METRIC_DOCS
        from barstore import horizons as H
        declared = set(H.required_metrics(H.batch_horizons()))
        missing = sorted(declared - set(METRIC_DOCS))
        assert missing == [], f"metrics computed but not documented: {missing}"

    def test_every_documented_metric_has_what_and_why(self):
        import sys, os
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
        from glossary_docs import METRIC_DOCS
        thin = [k for k, v in METRIC_DOCS.items()
                if not v.get("what") or not v.get("why") or not v.get("group")]
        assert thin == [], f"incomplete glossary entries: {thin}"

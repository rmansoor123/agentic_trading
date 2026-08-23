"""Task 9: screening API — filter the cached enriched report."""
import pytest
from fastapi.testclient import TestClient

from demo_data import generate_demo_store
from service import EngineService
from app import create_app


@pytest.fixture
def svc(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    s = EngineService(str(tmp_path))
    s.precompute()                       # build the cache the screener reads
    return s


def test_screen_by_direction(svc):
    r = svc.screen_leads(direction="buy")
    assert r["match_count"] == len(r["leads"])
    assert all(x["direction"] == "BUY" for x in r["leads"])


def test_screen_by_market_cap(svc):
    r = svc.screen_leads(mcap_min=1e11)   # >$100B
    assert r["match_count"] > 0
    assert all(x["market_cap"] >= 1e11 for x in r["leads"])


def test_screen_by_sector(svc):
    r = svc.screen_leads(sectors=["Technology"])
    assert all(x["sector"] == "Technology" for x in r["leads"])


def test_leads_carry_score_100(svc):
    r = svc.screen_leads()
    assert all(0 <= x["score_100"] <= 100 for x in r["leads"])


def test_sectors_list(svc):
    assert "Technology" in svc.sectors_list()


@pytest.fixture
def client(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    c = TestClient(create_app(str(tmp_path)))
    end = c.get("/api/meta").json()["universe_asof"]
    c.post("/api/refresh", params={"as_of": end})
    return c


def test_leads_endpoint(client):
    r = client.get("/api/leads", params={"direction": "buy", "top_n": 5})
    assert r.status_code == 200
    body = r.json()
    assert "leads" in body and "match_count" in body and "total_matches" in body
    # scored shape: each lead carries composite_score and confidence
    for L in body["leads"]:
        assert "composite_score" in L and "confidence" in L
    # direction=buy returns only BUY leads
    assert all(L["direction"] == "BUY" for L in body["leads"])


def test_sectors_endpoint(client):
    r = client.get("/api/sectors")
    assert r.status_code == 200 and "Technology" in r.json()

"""TDD for the FastAPI layer via TestClient (against a seeded synthetic store)."""
import pytest
from fastapi.testclient import TestClient

from demo_data import generate_demo_store, DEMO_TICKERS
from app import create_app


@pytest.fixture
def client(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    return TestClient(create_app(str(tmp_path)))


def test_meta(client):
    r = client.get("/api/meta")
    assert r.status_code == 200
    assert r.json()["survivorship_biased"] is True


def test_dates(client):
    r = client.get("/api/dates")
    assert r.status_code == 200
    assert isinstance(r.json(), list) and len(r.json()) > 50


def test_strategies(client):
    r = client.get("/api/strategies")
    assert r.status_code == 200
    assert len({s["name"] for s in r.json()}) == 3


def test_today(client):
    end = client.get("/api/meta").json()["universe_asof"]
    r = client.get("/api/today", params={"as_of": end})
    assert r.status_code == 200
    body = r.json()
    assert len(body["recommendations"]) == len(DEMO_TICKERS)
    assert body["recommendations"][0]["current_price"] > 0


def test_today_bad_date_is_422(client):
    r = client.get("/api/today", params={"as_of": "1990-01-01"})
    assert r.status_code == 422
    assert "error" in r.json()


def test_backtest(client):
    dates = client.get("/api/dates").json()
    r = client.post("/api/backtest", json={
        "strategy": "ma_crossover", "params": {"fast": 5, "slow": 20},
        "top_n": 3, "start": dates[0], "end": dates[-1],
        "account_value": 100000.0, "commission_bps": 5.0})
    assert r.status_code == 200
    body = r.json()
    assert len(body["equity_curve"]) > 50
    assert "verdict" in body["scorecard"]


def test_backtest_unknown_strategy_is_422(client):
    dates = client.get("/api/dates").json()
    r = client.post("/api/backtest", json={
        "strategy": "nope", "params": {}, "top_n": 3,
        "start": dates[0], "end": dates[-1]})
    assert r.status_code == 422


def test_scorecard(client):
    dates = client.get("/api/dates").json()
    r = client.get("/api/scorecard", params={
        "strategy": "momentum", "top_n": 3, "start": dates[0], "end": dates[-1]})
    assert r.status_code == 200
    assert "sharpe" in r.json()


def test_paper_flow(client):
    dates = client.get("/api/dates").json()
    rec = client.post("/api/paper/record", params={"as_of": dates[-30]})
    assert rec.status_code == 200
    journal = client.get("/api/paper/journal")
    assert journal.status_code == 200 and len(journal.json()) > 0
    live = client.get("/api/paper/livescorecard")
    assert live.status_code == 200 and "num_evaluated" in live.json()

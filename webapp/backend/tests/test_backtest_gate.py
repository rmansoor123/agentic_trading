"""Step 2: gate backtesting on the full dataset (not vectorized yet)."""
import pytest
from fastapi.testclient import TestClient

from demo_data import generate_demo_store
from service import EngineService, BadRequest
from app import create_app


@pytest.fixture
def svc(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    return EngineService(str(tmp_path))


def test_backtest_available_on_small_store(svc):
    assert svc.backtest_available() is True          # demo has 10 tickers <= 200


def test_backtest_gated_when_universe_too_large(svc):
    svc.MAX_BACKTEST_TICKERS = 5                      # demo's 10 now exceeds the cap
    assert svc.backtest_available() is False
    dates = svc.trading_dates()
    with pytest.raises(BadRequest):
        svc.backtest("ma_crossover", {}, 3, dates[0], dates[-1], 100000.0, 5.0)


def test_backtest_available_endpoint(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    c = TestClient(create_app(str(tmp_path)))
    r = c.get("/api/backtest/available")
    assert r.status_code == 200
    assert r.json()["available"] is True

"""TDD for the backend service layer (thin adapter over the engine).

Every method must return JSON-serializable data and raise BadRequest on bad input.
"""
import pytest

from demo_data import generate_demo_store, DEMO_TICKERS
from service import EngineService, BadRequest


@pytest.fixture
def svc(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    return EngineService(str(tmp_path))


def test_meta(svc):
    m = svc.meta()
    assert m["survivorship_biased"] is True
    assert m["vendor"] == "synthetic-demo"
    assert ".." in m["history_range"]


def test_trading_dates(svc):
    dates = svc.trading_dates()
    assert dates == sorted(dates) and len(dates) > 100
    assert dates[-1] == svc.meta()["universe_asof"]


def test_strategies_catalog(svc):
    strats = svc.strategies()
    names = {s["name"] for s in strats}
    assert {"ma_crossover", "mean_reversion", "momentum"} <= names
    ma = next(s for s in strats if s["name"] == "ma_crossover")
    assert "fast" in ma["params"] and "description" in ma


def test_today_shape(svc):
    end = svc.meta()["universe_asof"]
    rep = svc.today(as_of=end, account_value=100000.0)
    assert rep["survivorship_biased"] is True
    assert len(rep["recommendations"]) == len(DEMO_TICKERS)
    r0 = rep["recommendations"][0]
    assert {"ticker", "direction", "rank", "score", "contributions",
            "current_price", "suggested_weight", "suggested_dollars"} <= set(r0)
    assert r0["current_price"] > 0
    assert "summary" in rep and rep["risk_status"] in ("within limits", "breached")


def test_today_rejects_bad_date(svc):
    with pytest.raises(BadRequest):
        svc.today(as_of="1990-01-01", account_value=100000.0)


def test_backtest_shape(svc):
    end = svc.meta()["universe_asof"]
    dates = svc.trading_dates()
    res = svc.backtest(strategy="ma_crossover", params={"fast": 5, "slow": 20},
                       top_n=3, start=dates[0], end=end,
                       account_value=100000.0, commission_bps=5.0)
    assert len(res["equity_curve"]) > 50
    assert {"date", "equity"} <= set(res["equity_curve"][0])
    assert len(res["benchmark_curve"]) == len(res["equity_curve"])
    assert "sharpe" in res["scorecard"] and "verdict" in res["scorecard"]
    assert res["costs"]["total_costs"] >= 0
    assert len(res["drawdown_curve"]) == len(res["equity_curve"])


def test_backtest_rejects_unknown_strategy(svc):
    end = svc.meta()["universe_asof"]
    dates = svc.trading_dates()
    with pytest.raises(BadRequest):
        svc.backtest(strategy="does_not_exist", params={}, top_n=3,
                     start=dates[0], end=end, account_value=100000.0, commission_bps=0.0)


def test_scorecard(svc):
    end = svc.meta()["universe_asof"]
    dates = svc.trading_dates()
    sc = svc.scorecard(strategy="momentum", params={}, top_n=3,
                       start=dates[0], end=end, account_value=100000.0)
    assert {"cagr", "sharpe", "max_drawdown", "net_return",
            "benchmark_return", "verdict", "num_trades"} <= set(sc)


def test_paper_record_journal_livescorecard(svc):
    dates = svc.trading_dates()
    # record two historical days so outcomes (5-day forward) can be evaluated
    svc.paper_record(as_of=dates[-40], account_value=100000.0)
    svc.paper_record(as_of=dates[-30], account_value=100000.0)
    journal = svc.paper_journal()
    assert len(journal) > 0
    assert {"as_of", "ticker", "direction"} <= set(journal[0])
    live = svc.paper_livescorecard()
    assert "num_evaluated" in live and "win_rate" in live
    assert live["num_evaluated"] >= 0

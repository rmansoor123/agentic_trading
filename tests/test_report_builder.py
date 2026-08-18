import pandas as pd
from barstore.store.barstore import BarStore
from barstore.strategy.runner import StrategyRunner
from barstore.strategy.baselines.ma_crossover import MACrossover
from barstore.ranking.combiner import WeightedEnsemble
from barstore.ranking.ranker import Ranker
from barstore.risk.sizing import FixedFractional
from barstore.risk.constructor import RiskManagedConstructor
from barstore.report.builder import ReportBuilder


def _store(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_bars(pd.DataFrame([
        {"ticker": "AAA", "date": f"2020-01-{i+1:02d}", "open": c, "high": c, "low": c,
         "close": c, "volume": 100000, "source": "eodhd", "ingested_at": "t"}
        for i, c in enumerate([10, 11, 12, 13, 14])
    ]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.write_securities(pd.DataFrame([
        {"ticker": "AAA", "name": "A", "exchange": "NASDAQ", "type": "common", "sector": "Tech",
         "industry": "SW", "first_date": "2020-01-01", "last_date": "2020-01-05", "is_active": True,
         "market_cap": 0.0, "shares_outstanding": 0.0},
    ]))
    store.set_meta(universe_asof="2020-01-05", history_range="2020", vendor="eodhd")
    store.mark_validated("t")
    return store


def _builder(store, **kw):
    runner = StrategyRunner(store, lookback=10)
    ranker = Ranker(runner, [MACrossover(fast=2, slow=4, k=10.0)], WeightedEnsemble(),
                    {"ma_crossover": 1.0})
    risk = RiskManagedConstructor(store, FixedFractional(), max_position=1.0, max_total=1.0)
    return ReportBuilder(store, ranker, risk, account_value=100000.0, stop_pct=0.08, **kw)


def test_build_normal_day(tmp_path):
    store = _store(tmp_path)
    report = _builder(store).build(as_of="2020-01-05", current_holdings=[])
    assert report.risk_status == "within limits"
    assert report.survivorship_biased is True
    rec = report.recommendations[0]
    assert rec.ticker == "AAA" and rec.direction == "BUY" and rec.rank == 1
    assert abs(rec.score - 80.0) < 1e-9
    assert abs(rec.suggested_weight - 1.0) < 1e-9
    assert abs(rec.stop - 14.0 * 0.92) < 1e-9       # price 14 * (1 - 0.08)
    # risk-based sizing: risk/sh = 14 - 12.88 = 1.12; shares = floor(1000 / 1.12) = 892
    assert abs(rec.risk_per_share - 1.12) < 1e-9
    assert rec.suggested_shares == 892
    assert abs(rec.suggested_dollars - 892 * 14) < 1e-9
    assert abs(rec.target - (14.0 + 2 * 1.12)) < 1e-9   # entry + 2R
    assert report.summary == "1 new buy, 0 exits; portfolio risk within limits."


def test_holdings_diff_counts_exit(tmp_path):
    store = _store(tmp_path)
    report = _builder(store).build(as_of="2020-01-05", current_holdings=["ZZZ"])
    # AAA is a new buy; held ZZZ is not recommended -> exit
    assert report.summary == "1 new buy, 1 exit; portfolio risk within limits."


def test_drawdown_breach_suppresses_buys(tmp_path):
    store = _store(tmp_path)
    report = _builder(store, max_drawdown=0.2).build(
        as_of="2020-01-05", current_holdings=[], equity_curve=[100.0, 70.0])
    assert report.risk_status == "breached"
    assert "RISK LIMIT BREACHED" in report.summary
    assert all(r.suggested_weight == 0.0 for r in report.recommendations)

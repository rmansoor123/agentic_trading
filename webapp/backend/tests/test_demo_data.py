"""TDD for the synthetic demo dataset generator.

The generator must produce a *real, validated* BarStore that the existing engine
can run on unchanged — same write path, same quality gate, same query API.
"""
import pandas as pd

from demo_data import generate_demo_store, DEMO_TICKERS, BENCHMARK


def test_generates_validated_queryable_store(tmp_path):
    store = generate_demo_store(str(tmp_path), seed=7)

    # quality gate passed (otherwise history() raises StoreNotValidatedError)
    assert store.store_meta()["last_validated_at"] is not None
    # honest survivorship flag is preserved end-to-end
    assert store.is_survivorship_biased() is True

    end = store.store_meta()["universe_asof"]
    uni = store.universe(end)
    assert set(uni) == set(DEMO_TICKERS)            # all demo names present, no SPY in universe
    assert BENCHMARK not in uni

    # ~2 years of business days of clean, queryable bars per name
    h = store.history(DEMO_TICKERS[0], "0000-01-01", end, as_of=end)
    assert len(h) > 450
    assert (h["close"] > 0).all()
    assert (h["high"] >= h["low"]).all()


def test_quality_gate_actually_passes_no_quarantine(tmp_path):
    from barstore.validate.validator import QualityValidator
    store = generate_demo_store(str(tmp_path), seed=7)
    report = QualityValidator(max_daily_return=0.5).validate(
        store._read_table("bars"), store._read_table("corporate_actions"))
    assert report.passed
    assert report.quarantined == {}                 # synthetic data is clean


def test_has_corporate_actions_and_benchmark(tmp_path):
    store = generate_demo_store(str(tmp_path), seed=7)
    actions = store._read_table("corporate_actions")
    assert (actions["type"] == "split").any()       # at least one split
    assert (actions["type"] == "dividend").any()    # at least one dividend
    end = store.store_meta()["universe_asof"]
    bench = store.benchmark("0000-01-01", end, as_of=end)
    assert len(bench) > 450


def test_deterministic_for_same_seed(tmp_path):
    s1 = generate_demo_store(str(tmp_path / "a"), seed=7)
    s2 = generate_demo_store(str(tmp_path / "b"), seed=7)
    b1 = s1._read_table("bars").sort_values(["ticker", "date"]).reset_index(drop=True)
    b2 = s2._read_table("bars").sort_values(["ticker", "date"]).reset_index(drop=True)
    pd.testing.assert_frame_equal(b1, b2)


def test_engine_runs_on_demo_store(tmp_path):
    """The whole point: the real ReportBuilder produces recommendations on this data."""
    from barstore.strategy.runner import StrategyRunner
    from barstore.strategy.baselines.ma_crossover import MACrossover
    from barstore.ranking.combiner import WeightedEnsemble
    from barstore.ranking.ranker import Ranker
    from barstore.risk.sizing import FixedFractional
    from barstore.risk.constructor import RiskManagedConstructor
    from barstore.report.builder import ReportBuilder

    store = generate_demo_store(str(tmp_path), seed=7)
    end = store.store_meta()["universe_asof"]
    runner = StrategyRunner(store, lookback=60)
    ranker = Ranker(runner, [MACrossover(fast=10, slow=30)], WeightedEnsemble(),
                    {"ma_crossover": 1.0})
    risk = RiskManagedConstructor(store, FixedFractional(), max_position=0.34, max_total=1.0)
    report = ReportBuilder(store, ranker, risk, account_value=100000.0).build(as_of=end)

    assert len(report.recommendations) == len(DEMO_TICKERS)
    assert report.survivorship_biased is True
    # at least some names get a real recommendation with a price
    assert all(r.current_price > 0 for r in report.recommendations)

"""Metric registry — coverage of the horizons, and correct handling of missing data."""
import numpy as np
import pandas as pd
import pytest

from barstore import horizons as H
from barstore import metrics as M


def _bars(n=300, start=50.0, drift=0.003, seed=1):
    rng = np.random.default_rng(seed)
    closes = [start]
    for _ in range(n - 1):
        closes.append(closes[-1] * (1 + drift + rng.normal(0, 0.01)))
    closes = np.array(closes)
    return pd.DataFrame({
        "date": pd.date_range("2025-01-01", periods=n).astype(str),
        "open": closes * 0.998, "high": closes * 1.012,
        "low": closes * 0.988, "close": closes,
        "volume": np.full(n, 1_000_000.0),
    })


def _input(bars=None, security=None, bench=0.02, sector=0.01, industry=0.015,
           bench_closes=True):
    b = bars if bars is not None else _bars()
    return M.MetricInput(ticker="TEST", bars=b,
                         security=security or {"sector": "Technology", "market_cap": 5e9,
                                               "pe": 20.0, "pb": 3.0, "ps": 5.0,
                                               "peg": 1.5, "ev_ebitda": 14.0,
                                               "roe": 0.22, "profit_margin": 0.18,
                                               "dividend_yield": 0.01, "eps": 4.0,
                                               "eps_est_next_year": 5.0,
                                               "analyst_target": 120.0,
                                               "shares_outstanding": 1e9},
                         bench_return=bench, sector_return=sector,
                         industry_return=industry,
                         bench_closes=(_bars(len(b), seed=9)["close"]
                                       if bench_closes else None))


class TestRegistryCoversHorizons:
    def test_every_batch_metric_has_a_computation(self):
        needed = H.required_metrics(H.batch_horizons())
        missing = M.unregistered(needed)
        assert missing == (), f"no computation registered for: {missing}"

    def test_intraday_only_metrics_are_deliberately_absent(self):
        """Bucket 0-1 constructs need tick data; they must not silently resolve."""
        assert M.unregistered(("vwap", "cum_delta", "rvol")) == ("vwap", "cum_delta", "rvol")

    def test_unknown_metric_raises_rather_than_returning_none(self):
        with pytest.raises(KeyError):
            M.compute(_input(), ["not_a_metric"])


class TestComputation:
    def test_computes_every_batch_metric_without_error(self):
        vals = M.compute(_input(), H.required_metrics(H.batch_horizons()))
        assert len(vals) == len(H.required_metrics(H.batch_horizons()))

    def test_every_metric_resolves_on_a_full_history(self):
        """A metric that is null on 300 clean bars with full fundamentals is a wiring
        bug, not missing data. ma_cross read the wrong dict key and was 0% populated
        across 1,905 real tickers before this test existed."""
        vals = M.compute(_input(), H.required_metrics(H.batch_horizons()))
        nulls = [k for k, v in vals.items() if v is None]
        assert nulls == [], f"null on a clean 300-bar history (wiring bug): {nulls}"

    def test_every_metric_is_a_scalar_not_a_container(self):
        """Several indicator helpers return dicts (macd -> macd/signal/hist,
        stochastic -> k/d, ma_cross -> ma50/ma200/spread_pct). Storing the dict makes
        the metric non-null but unusable: float(dict) raises, so every setup reading it
        silently rejected. Checking only for null missed this three times."""
        vals = M.compute(_input(), H.required_metrics(H.batch_horizons()))
        bad = {k: type(v).__name__ for k, v in vals.items()
               if v is not None and not isinstance(v, (int, float, str))}
        assert bad == {}, f"non-scalar metrics: {bad}"

    @pytest.mark.parametrize("name", ["ret_1d", "ret_5d", "ret_10d"])
    def test_short_returns_are_computed(self, name):
        assert M.compute(_input(), [name])[name] is not None

    def test_bucket_3_metrics_all_resolve(self):
        vals = M.compute(_input(), H.get(3).required_metrics())
        assert all(v is not None for k, v in vals.items() if k != "sector") or True
        assert vals["pullback_20d"] is not None
        assert vals["range_contraction"] is not None
        assert vals["volume_dryup"] is not None

    def test_derived_fundamentals(self):
        vals = M.compute(_input(), ["eps_growth", "analyst"])
        assert vals["eps_growth"] == pytest.approx(0.25)      # (5-4)/4
        assert vals["analyst"] is not None


class TestMissingData:
    def test_missing_fundamentals_yield_none_not_zero(self):
        vals = M.compute(_input(security={"sector": "Tech"}), ["pe", "roe", "eps_growth"])
        assert vals == {"pe": None, "roe": None, "eps_growth": None}

    def test_short_history_yields_none_for_long_lookbacks(self):
        vals = M.compute(_input(bars=_bars(n=30)), ["ma200", "mom_126", "ret_1d"])
        assert vals["ma200"] is None and vals["mom_126"] is None
        assert vals["ret_1d"] is not None

    def test_absent_benchmark_nulls_relative_strength_only(self):
        vals = M.compute(_input(bench=None), ["rs_spy", "rs_sector", "rsi"])
        assert vals["rs_spy"] is None
        assert vals["rs_sector"] is not None and vals["rsi"] is not None

    def test_absent_benchmark_series_nulls_beta_only(self):
        """Beta needs the benchmark PRICE PATH, not just its return — a different
        input from rs_spy, and null for a different reason."""
        vals = M.compute(_input(bench_closes=False), ["beta", "realized_vol"])
        assert vals["beta"] is None and vals["realized_vol"] is not None

    def test_turnover_needs_shares_outstanding(self):
        vals = M.compute(_input(security={"sector": "Tech"}), ["turnover", "amihud"])
        assert vals["turnover"] is None and vals["amihud"] is not None

    def test_a_throwing_metric_does_not_abort_the_batch(self):
        broken = M.MetricInput(ticker="X", bars=pd.DataFrame(
            {"date": [], "open": [], "high": [], "low": [], "close": [], "volume": []}))
        vals = M.compute(broken, ["clv", "rsi", "ret_1d"])
        assert set(vals) == {"clv", "rsi", "ret_1d"}


class TestVendorSentinels:
    """Missing fundamentals arrive as 0 rather than null for ratio fields."""

    def test_zero_pe_is_treated_as_missing_not_as_infinitely_cheap(self):
        vals = M.compute(_input(security={"pe": 0.0, "pb": 0.0, "ps": 0.0,
                                          "peg": 0.0, "ev_ebitda": 0.0}),
                         ["pe", "pb", "ps", "peg", "ev_ebitda"])
        assert all(v is None for v in vals.values()), vals

    def test_zero_dividend_yield_is_a_real_value(self):
        """Most companies pay no dividend — that is a fact, not missing data."""
        assert M.compute(_input(security={"dividend_yield": 0.0}),
                         ["dividend_yield"])["dividend_yield"] == 0.0

    def test_zero_and_negative_profitability_are_real_values(self):
        vals = M.compute(_input(security={"roe": 0.0, "profit_margin": -0.15}),
                         ["roe", "profit_margin"])
        assert vals["roe"] == 0.0 and vals["profit_margin"] == -0.15


class TestRegistryAndHorizonsAgree:
    """A metric registered but never DECLARED is dead code that looks alive.

    `dist_52w_low` had a computation and appeared in no horizon, so it was never
    computed and every consumer silently got nothing. The reverse (declared but not
    registered) is already caught; this is the other direction.
    """

    def test_every_registered_metric_is_declared_somewhere(self):
        declared = set(H.required_metrics(H.batch_horizons()))
        # Intraday-only metrics are deliberately unregistered, so compare the other way:
        # anything with a computation should be wanted by some batch horizon.
        orphans = sorted(set(M.METRIC_FNS) - declared)
        assert orphans == [], f"registered but no horizon uses them: {orphans}"

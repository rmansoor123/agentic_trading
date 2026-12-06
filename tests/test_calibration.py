"""Calibration harness — panel construction, forward returns, and outcome stats.

The lookahead test is the important one: computing a forward return from the signal
day's own close makes any rule look profitable, and it is the single easiest way to
fool yourself when calibrating.
"""
import numpy as np
import pandas as pd
import pytest

from barstore.calibration import (build_panel, attach_forward_returns, evaluate,
                                  sweep, baseline)


def _bars(tickers=("A", "B"), n=320, seed=3):
    rng = np.random.default_rng(seed)
    rows = []
    for t in tickers:
        c = 100.0
        for i in range(n):
            c *= 1 + rng.normal(0.0005, 0.015)
            rows.append({"ticker": t, "date": f"2024-{1 + i // 28:02d}-{1 + i % 28:02d}",
                         "open": c * 0.999, "high": c * 1.012, "low": c * 0.988,
                         "close": c, "volume": 1e6 * (1 + rng.normal(0, 0.1))})
    return pd.DataFrame(rows)


class TestBuildPanel:
    def test_computes_the_gating_metrics(self):
        p = build_panel(_bars())
        for c in ("ma50", "ma200", "atr_pct", "rsi", "clv", "pullback_20d",
                  "range_contraction", "volume_dryup", "swing_low_10", "ret_5d"):
            assert c in p.columns, c

    def test_drops_tickers_without_enough_history(self):
        short = _bars(tickers=("S",), n=50)
        assert build_panel(short, min_bars=260).empty

    def test_metrics_are_per_ticker_not_pooled(self):
        """A rolling mean that leaks across tickers is silently wrong everywhere."""
        p = build_panel(_bars(tickers=("A", "B")))
        a = p[p["ticker"] == "A"]
        manual = a["close"].rolling(50).mean().iloc[-1]
        assert a["ma50"].iloc[-1] == pytest.approx(manual)

    def test_first_rows_of_each_ticker_are_nan_not_borrowed(self):
        p = build_panel(_bars())
        first_b = p[p["ticker"] == "B"].iloc[0]
        assert pd.isna(first_b["ma200"])

    def test_atr_pct_is_a_fraction_of_price(self):
        p = build_panel(_bars()).dropna(subset=["atr_pct"])
        assert 0 < p["atr_pct"].median() < 0.2


class TestForwardReturns:
    def test_entry_is_the_next_open_not_todays_close(self):
        """Using the signal day's close as the entry is lookahead: the signal is only
        knowable after that close, so it is not a price you could have traded."""
        p = attach_forward_returns(build_panel(_bars()), horizons=(1,))
        a = p[p["ticker"] == "A"].reset_index(drop=True)
        i = 260
        assert a.loc[i, "entry_px"] == pytest.approx(a.loc[i + 1, "open"])

    def test_forward_return_uses_only_future_bars(self):
        p = attach_forward_returns(build_panel(_bars()), horizons=(5,))
        a = p[p["ticker"] == "A"].reset_index(drop=True)
        i = 260
        expected = a.loc[i + 5, "close"] / a.loc[i + 1, "open"] - 1.0
        assert a.loc[i, "fwd_5d"] == pytest.approx(expected)

    def test_last_rows_have_no_forward_return(self):
        p = attach_forward_returns(build_panel(_bars()), horizons=(5,))
        a = p[p["ticker"] == "A"]
        assert pd.isna(a["fwd_5d"].iloc[-1])

    def test_forward_returns_do_not_leak_across_tickers(self):
        p = attach_forward_returns(build_panel(_bars()), horizons=(1,))
        last_a = p[p["ticker"] == "A"].iloc[-1]
        assert pd.isna(last_a["fwd_1d"])


class TestEvaluate:
    def _sample(self, returns, atr_pct=0.02, dates=None):
        n = len(returns)
        return pd.DataFrame({"fwd_5d": returns, "atr_pct": [atr_pct] * n,
                             "date": dates or [f"d{i}" for i in range(n)]})

    def test_hit_rate_counts_positive_outcomes(self):
        r = evaluate(self._sample([0.05, 0.05, -0.02, -0.02]), "fwd_5d", stop_atr=2.0)
        assert r.hit_rate == pytest.approx(0.5)

    def test_expectancy_is_positive_when_wins_outweigh_losses(self):
        r = evaluate(self._sample([0.10, -0.02, -0.02, -0.02]), "fwd_5d", stop_atr=2.0)
        assert r.expectancy_R > 0

    def test_expectancy_is_negative_when_losses_dominate(self):
        r = evaluate(self._sample([0.01, 0.01, -0.10, -0.10]), "fwd_5d", stop_atr=2.0)
        assert r.expectancy_R < 0

    def test_r_multiple_normalises_by_volatility(self):
        """The same percentage move is a different trade on a quiet vs a wild name."""
        quiet = evaluate(self._sample([0.03] * 4, atr_pct=0.01), "fwd_5d", stop_atr=2.0)
        wild = evaluate(self._sample([0.03] * 4, atr_pct=0.06), "fwd_5d", stop_atr=2.0)
        assert quiet.avg_R > wild.avg_R

    def test_reports_distinct_dates_because_same_day_names_are_not_independent(self):
        r = evaluate(self._sample([0.01] * 6, dates=["d1"] * 6), "fwd_5d", stop_atr=2.0)
        assert r.n == 6 and r.n_dates == 1

    def test_empty_sample_returns_none(self):
        assert evaluate(pd.DataFrame({"fwd_5d": [], "atr_pct": [], "date": []}),
                        "fwd_5d", stop_atr=2.0) is None


class TestSweep:
    def test_varies_one_threshold_and_reports_each(self):
        p = attach_forward_returns(build_panel(_bars()), horizons=(5,))
        base = p["close"] > 0
        rows = sweep(p, base, "rsi", [30, 50, 70], "le", "fwd_5d", stop_atr=2.0)
        assert [r.threshold for r in rows] == [30.0, 50.0, 70.0]

    def test_looser_thresholds_admit_more_observations(self):
        p = attach_forward_returns(build_panel(_bars()), horizons=(5,))
        base = p["close"] > 0
        rows = sweep(p, base, "rsi", [30, 90], "le", "fwd_5d", stop_atr=2.0)
        assert rows[1].n > rows[0].n

    def test_baseline_covers_the_whole_universe(self):
        p = attach_forward_returns(build_panel(_bars()), horizons=(5,))
        b = baseline(p, "fwd_5d", stop_atr=2.0)
        assert b is not None and b.n > 0


class TestOutlierRobustness:
    def test_a_single_lottery_ticket_cannot_dominate_the_mean(self):
        """R-multiples are violently fat-tailed. The first run of this harness reported
        a baseline avgR of +2.7 and a 'gate' improving it to +4.9 purely by admitting
        more outliers — the same defect the rank-normalisation work fixed elsewhere."""
        normal = [0.01] * 200
        with_outlier = normal + [50.0]          # one 2,500% move
        a = evaluate(pd.DataFrame({"fwd_5d": normal, "atr_pct": [0.02] * 200,
                                   "date": [f"d{i}" for i in range(200)]}),
                     "fwd_5d", stop_atr=2.0)
        b = evaluate(pd.DataFrame({"fwd_5d": with_outlier, "atr_pct": [0.02] * 201,
                                   "date": [f"d{i}" for i in range(201)]}),
                     "fwd_5d", stop_atr=2.0)
        assert abs(b.avg_R - a.avg_R) < 0.5, "one outlier moved the winsorised mean"

    def test_median_r_is_reported(self):
        r = evaluate(pd.DataFrame({"fwd_5d": [0.02, 0.04, -0.01], "atr_pct": [0.02] * 3,
                                   "date": ["a", "b", "c"]}), "fwd_5d", stop_atr=2.0)
        assert r.median_R is not None


class TestBetaAgainstTheBenchmark:
    """The benchmark's return is SPY's own day-over-day change. Computed on the merged
    panel (sorted by ticker, not grouped) the first row of each ticker took SPY's
    "return" from the previous ticker's last date — a bogus value inside its window."""

    def _data(self, n=700, late=300, seed=8):
        rng = np.random.default_rng(seed)
        dates = pd.bdate_range("2022-01-03", periods=n).strftime("%Y-%m-%d")
        m = rng.normal(0.0003, 0.011, n)
        bench = pd.DataFrame({"date": dates, "close": 400 * np.exp(np.cumsum(m))})
        frames = []
        for t, start in (("AAA", 0), ("BBB", late)):        # BBB lists later
            r = 1.2 * m[start:] + rng.normal(0, 0.01, n - start)
            c = 50 * np.exp(np.cumsum(r))
            frames.append(pd.DataFrame({
                "ticker": t, "date": dates[start:], "close": c, "open": c,
                "high": c * 1.01, "low": c * 0.99, "volume": 1e6}))
        return pd.concat(frames, ignore_index=True), bench

    def test_a_later_listing_beta_ignores_the_other_tickers_data(self):
        from barstore.calibration import add_professional
        bars, bench = self._data()
        both = add_professional(build_panel(bars), bench)
        alone = add_professional(build_panel(bars[bars["ticker"] == "BBB"]), bench)
        b_both = both[both["ticker"] == "BBB"].set_index("date")["beta"]
        b_alone = alone.set_index("date")["beta"]
        assert b_both.notna().sum() > 300
        pd.testing.assert_series_equal(b_both, b_alone, check_exact=False, rtol=1e-9)

    def test_first_ticker_beta_is_unchanged_by_the_second(self):
        from barstore.calibration import add_professional
        bars, bench = self._data()
        both = add_professional(build_panel(bars), bench)
        alone = add_professional(build_panel(bars[bars["ticker"] == "AAA"]), bench)
        pd.testing.assert_series_equal(both[both["ticker"] == "AAA"].set_index("date")["beta"],
                                       alone.set_index("date")["beta"],
                                       check_exact=False, rtol=1e-9)

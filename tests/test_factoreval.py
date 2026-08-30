"""Factor evaluation — IC, decay, monotonicity, correlation.

The sign and magnitude tests matter most: an IC harness that reports a strong
relationship where none exists, or gets the sign backwards, would silently justify
whatever weights we already have.
"""
import numpy as np
import pandas as pd
import pytest

from barstore.factoreval import (information_coefficient, decay_curve,
                                 quantile_returns, factor_correlation,
                                 redundant_groups)


def _panel(n_dates=60, n_names=100, signal_strength=0.0, seed=7, horizons=(5,)):
    """A panel where `good` predicts forward return with the given strength and
    `noise` predicts nothing."""
    rng = np.random.default_rng(seed)
    rows = []
    for d in range(n_dates):
        good = rng.normal(size=n_names)
        noise = rng.normal(size=n_names)
        for h in horizons:
            pass
        fwd = signal_strength * good + rng.normal(size=n_names)
        for i in range(n_names):
            r = {"date": f"d{d:03d}", "ticker": f"T{i:03d}",
                 "good": good[i], "noise": noise[i], "inverse": -good[i]}
            for h in horizons:
                r[f"fwd_{h}d"] = fwd[i]
            rows.append(r)
    return pd.DataFrame(rows)


class TestInformationCoefficient:
    def test_detects_a_real_relationship(self):
        r = information_coefficient(_panel(signal_strength=0.5), "good", "fwd_5d")
        assert r.mean_ic > 0.2 and r.icir > 1.0

    def test_reports_near_zero_for_noise(self):
        r = information_coefficient(_panel(signal_strength=0.5), "noise", "fwd_5d")
        assert abs(r.mean_ic) < 0.05, f"noise scored IC {r.mean_ic:.3f}"

    def test_sign_follows_the_relationship(self):
        p = _panel(signal_strength=0.5)
        assert information_coefficient(p, "inverse", "fwd_5d").mean_ic < -0.2

    def test_icir_rewards_consistency_not_magnitude(self):
        """A steady 0.03 beats a wild 0.05 — that is the point of ICIR."""
        strong = information_coefficient(_panel(signal_strength=0.5), "good", "fwd_5d")
        weak = information_coefficient(_panel(signal_strength=0.1), "good", "fwd_5d")
        assert strong.icir > weak.icir

    def test_hit_rate_counts_dates_agreeing_with_the_mean(self):
        r = information_coefficient(_panel(signal_strength=0.5), "good", "fwd_5d")
        assert r.hit_rate > 0.8

    def test_ic_is_computed_per_date_not_pooled(self):
        r = information_coefficient(_panel(n_dates=60), "good", "fwd_5d")
        assert r.n_dates == 60 and len(r.series) == 60

    def test_thin_cross_sections_are_skipped(self):
        assert information_coefficient(_panel(n_names=5), "good", "fwd_5d") is None

    def test_too_few_dates_returns_none(self):
        assert information_coefficient(_panel(n_dates=5), "good", "fwd_5d") is None

    def test_missing_column_returns_none(self):
        assert information_coefficient(_panel(), "absent", "fwd_5d") is None

    def test_an_outlier_cannot_manufacture_an_ic(self):
        """Rank-based by design — the failure mode that produced |z| = 75 elsewhere."""
        p = _panel(signal_strength=0.0)
        p.loc[p.index[0], "noise"] = 1e9
        p.loc[p.index[0], "fwd_5d"] = 1e9
        assert abs(information_coefficient(p, "noise", "fwd_5d").mean_ic) < 0.05


class TestDecayCurve:
    def test_reports_an_ic_per_horizon(self):
        p = _panel(signal_strength=0.4, horizons=(1, 5, 21))
        d = decay_curve(p, "good", (1, 5, 21))
        assert set(d) == {1, 5, 21}

    def test_missing_horizons_are_omitted_not_zeroed(self):
        p = _panel(signal_strength=0.4, horizons=(5,))
        assert set(decay_curve(p, "good", (5, 63))) == {5}


class TestQuantileReturns:
    def test_a_real_factor_is_monotone_across_bins(self):
        q = quantile_returns(_panel(signal_strength=0.6, n_names=200), "good", "fwd_5d")
        assert q["monotonicity"] > 0.9 and q["spread"] > 0

    def test_noise_is_not_monotone(self):
        q = quantile_returns(_panel(signal_strength=0.6, n_names=200), "noise", "fwd_5d")
        assert abs(q["spread"]) < 0.2

    def test_inverse_factor_slopes_the_other_way(self):
        q = quantile_returns(_panel(signal_strength=0.6, n_names=200), "inverse", "fwd_5d")
        assert q["spread"] < 0

    def test_thin_panel_returns_none(self):
        assert quantile_returns(_panel(n_dates=5, n_names=200), "good", "fwd_5d") is None


class TestFactorCorrelation:
    def test_a_factor_correlates_perfectly_with_itself(self):
        c = factor_correlation(_panel(n_names=100), ["good", "noise"])
        assert c.loc["good", "good"] == pytest.approx(1.0)

    def test_detects_an_inverse_pair(self):
        c = factor_correlation(_panel(n_names=100), ["good", "inverse"])
        assert c.loc["good", "inverse"] == pytest.approx(-1.0, abs=0.01)

    def test_unrelated_factors_are_near_zero(self):
        c = factor_correlation(_panel(n_names=100), ["good", "noise"])
        assert abs(c.loc["good", "noise"]) < 0.1

    def test_fewer_than_two_factors_returns_empty(self):
        assert factor_correlation(_panel(), ["good"]).empty


class TestRedundantGroups:
    def test_groups_near_identical_factors(self):
        c = pd.DataFrame([[1.0, 0.95, 0.1], [0.95, 1.0, 0.1], [0.1, 0.1, 1.0]],
                         index=["a", "b", "c"], columns=["a", "b", "c"])
        assert redundant_groups(c, 0.8) == [["a", "b"]]

    def test_redundancy_is_transitive(self):
        """a~b and b~c means all three weight the same signal, even if a~c is lower."""
        c = pd.DataFrame([[1.0, 0.85, 0.6], [0.85, 1.0, 0.85], [0.6, 0.85, 1.0]],
                         index=["a", "b", "c"], columns=["a", "b", "c"])
        assert redundant_groups(c, 0.8) == [["a", "b", "c"]]

    def test_inverse_pairs_count_as_redundant(self):
        """A factor and its negation carry the same information."""
        c = pd.DataFrame([[1.0, -0.95], [-0.95, 1.0]], index=["a", "b"], columns=["a", "b"])
        assert redundant_groups(c, 0.8) == [["a", "b"]]

    def test_independent_factors_form_no_groups(self):
        c = pd.DataFrame([[1.0, 0.1], [0.1, 1.0]], index=["a", "b"], columns=["a", "b"])
        assert redundant_groups(c, 0.8) == []

    def test_empty_input(self):
        assert redundant_groups(pd.DataFrame()) == []


class TestRobustnessDefects:
    """Two defects the first real-data run exposed in this harness itself."""

    def test_quantile_means_are_not_dominated_by_one_extreme_mover(self):
        """An unwinsorised run reported a quintile mean of +3875%."""
        p = _panel(signal_strength=0.3, n_names=200)
        clean = quantile_returns(p, "good", "fwd_5d")
        p.loc[p.index[0], "fwd_5d"] = 1e6
        dirty = quantile_returns(p, "good", "fwd_5d")
        assert abs(dirty["spread"] - clean["spread"]) < 0.5

    def test_correlation_skips_dates_where_a_factor_is_missing(self):
        """Long-lookback factors are all-NaN early; averaging NaN matrices returned
        NaN for every pair involving pct_52w."""
        p = _panel(n_names=100)
        p.loc[p["date"] < "d010", "noise"] = float("nan")
        c = factor_correlation(p, ["good", "noise"])
        assert not c.isna().any().any(), "NaN leaked into the correlation matrix"

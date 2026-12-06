import math

import numpy as np
import pandas as pd
import pytest

from barstore.lab.verdict import (NW_LAG_MULTIPLE, NW_SMALL_SAMPLE_SCALE, PassBar, judge,
                                  newey_west_t, nw_lag, pass_t, period_means,
                                  regime_means)


def _dates(n):
    return pd.bdate_range("2015-01-01", periods=n).strftime("%Y-%m-%d")


def _regime(n):
    d = _dates(n)
    return pd.Series(np.where(np.arange(n) % 2 == 0, "up", "down"), index=d)


def test_newey_west_with_zero_lag_is_mean_over_its_standard_error():
    x = pd.Series(np.random.default_rng(0).normal(0.1, 1.0, 500))
    e = x - x.mean()
    expected = x.mean() / math.sqrt((e @ e / len(x)) / len(x))
    assert newey_west_t(x, 0) == pytest.approx(expected)


def test_newey_west_shrinks_t_for_overlapping_returns():
    rng = np.random.default_rng(1)
    shocks = rng.normal(0.02, 1.0, 2000)
    overlapped = pd.Series(np.convolve(shocks, np.ones(20) / 20, mode="valid"))
    assert abs(newey_west_t(overlapped, 20)) < abs(newey_west_t(overlapped, 0))
    assert math.isnan(newey_west_t(pd.Series([1.0] * 10), 1))


def test_period_means_drop_a_gap_before_each_boundary():
    s = pd.Series(np.arange(100, dtype=float), index=_dates(100))
    m = period_means(s, n_periods=5, gap=5)
    assert m[0] == pytest.approx(np.mean(np.arange(0, 15)))     # 0..19 minus last 5
    assert m[4] == pytest.approx(np.mean(np.arange(80, 100)))   # last block keeps all


def test_regime_means_split_by_date():
    s = pd.Series(np.arange(10, dtype=float), index=_dates(10))
    r = regime_means(s, _regime(10))
    assert r["up"] == (pytest.approx(4.0), 5) and r["down"] == (pytest.approx(5.0), 5)


def test_judge_passes_a_strong_consistent_signal():
    n = 1500
    s = pd.Series(np.random.default_rng(2).normal(0.004, 0.01, n), index=_dates(n))
    v = judge(s, horizon=2, regime=_regime(n))
    assert v.passed and v.reasons == [] and v.positive_periods == 5 and v.t > 3


def test_judge_reports_each_failure():
    n = 1500
    rng = np.random.default_rng(3)
    weak = pd.Series(rng.normal(0.0002, 0.01, n), index=_dates(n))
    v = judge(weak, horizon=2, regime=_regime(n))
    assert not v.passed and any(r.startswith("t ") for r in v.reasons)

    one_sided = pd.Series(np.where(np.arange(n) % 2 == 0, 0.02, -0.004)
                          + rng.normal(0, 0.001, n), index=_dates(n))
    v = judge(one_sided, horizon=2, regime=_regime(n))
    assert any("down-market" in r for r in v.reasons)

    short = pd.Series(rng.normal(0.004, 0.01, 200), index=_dates(200))
    v = judge(short, horizon=21, regime=_regime(200))
    assert any("history" in r for r in v.reasons)


def test_newey_west_matches_a_hand_computed_bartlett_sum():
    # x alternates 1.5, -0.5 (n = 30): mean 0.5, residuals +-1, so
    # gamma0 = 1, gamma1 = -29/30, gamma2 = 28/30 (sums divided by n).
    x = pd.Series(np.tile([1.5, -0.5], 15))
    # lag 0: S = 1                                    -> t = 0.5 / sqrt(1/30)
    assert newey_west_t(x, 0) == pytest.approx(0.5 * math.sqrt(30))
    # lag 1: S = 1 + 2(1/2)(-29/30) = 1/30           -> t = 0.5 / sqrt(1/900) = 15
    assert newey_west_t(x, 1) == pytest.approx(15.0)
    # lag 2: S = 1 + 2(2/3)(-29/30) + 2(1/3)(28/30) = 1/3 -> t = 0.5 * sqrt(90)
    assert newey_west_t(x, 2) == pytest.approx(0.5 * math.sqrt(90))


def test_pass_t_is_newey_west_at_the_sized_lag_with_the_small_sample_shrink():
    assert NW_LAG_MULTIPLE == 3 and NW_SMALL_SAMPLE_SCALE == 4.0
    assert nw_lag(21) == 63
    x = pd.Series(np.random.default_rng(4).normal(0.01, 1.0, 1000))
    raw = newey_west_t(x, 63)
    assert pass_t(x, 21) == pytest.approx(raw / (1 + 4.0 * 63 / 1000))
    x[::7] = np.nan                                    # n counts observed dates only
    n = int(x.notna().sum())
    assert pass_t(x, 21) == pytest.approx(newey_west_t(x, 63) / (1 + 4.0 * 63 / n))


def test_judge_reads_the_sized_t():
    n = 1500
    s = pd.Series(np.random.default_rng(6).normal(0.004, 0.01, n), index=_dates(n))
    assert judge(s, horizon=21, regime=_regime(n)).t == pytest.approx(pass_t(s, 21))

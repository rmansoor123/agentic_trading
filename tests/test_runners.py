import numpy as np
import pandas as pd
import pytest

from barstore.lab import runners as R


def _days(n):
    return [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2020-01-01", periods=n)]


def _bars(close, volume=None, open_=None):
    v = volume if volume is not None else close * 0 + 1e6
    return R.Bars(open_ if open_ is not None else close, close * 1.01, close * 0.99, close, v, close, close * v)


def test_repeats_are_dropped_from_the_last_kept_firing():
    x = pd.DataFrame({"A": [True] * 50})
    assert np.flatnonzero(R.spaced(x, 21)["A"]).tolist() == [0, 22, 44]


def test_outcomes_start_at_the_next_open_and_need_a_full_window():
    n = 40
    c = pd.DataFrame({"A": [10.0] * n, "B": [10.0] * n}, index=_days(n))
    c.iloc[12:, 0], c.iloc[8, 1] = 12.5, 7.0
    out = R.outcomes(_bars(c), c > 0)
    assert out["run"]["A"].iloc[5] == 1 and out["run"]["B"].iloc[5] == 0
    assert out["crash"]["B"].iloc[5] == 1 and out["crash"]["B"].iloc[8] == 0      # that day is past
    assert out["run"]["A"].iloc[12] == 0                                          # already up at the entry
    assert np.isnan(out["run"]["A"].iloc[-R.WINDOW]) and not np.isnan(out["run"]["A"].iloc[-R.WINDOW - 1])


def test_a_breakout_needs_volume_and_a_fresh_high():
    n = 330
    c = pd.DataFrame({"A": [20.0] * 5 + [10.0] * (n - 5), "B": [10.0] * n}, index=_days(n))
    c.iloc[0:5, 0] = 10.0
    c.iloc[100:300] = 9.0
    c.iloc[300:] = 11.0
    v = c * 0 + 1e6
    v.iloc[300, 0] = 3e6
    flat = pd.Series(100.0, index=c.index)
    p = R.patterns(_bars(c, v), flat, c.isna(), c * 0)
    fired = p["breakout"]
    assert fired["A"].iloc[300] and not fired["B"].iloc[300] and not fired["A"].iloc[301:].any()
    assert not p["squeeze"].any().any() and not p["earnings_gap"].any().any()


def test_patterns_do_not_see_the_future():
    rng = np.random.default_rng(0)
    n = 420
    c = pd.DataFrame(20 * np.exp(np.cumsum(rng.normal(0, 0.03, (n, 6)), axis=0)), index=_days(n), columns=list("ABCDEF"))
    v = pd.DataFrame(rng.uniform(1e6, 5e6, (n, 6)), index=c.index, columns=c.columns)
    spy, cover = pd.Series(100.0, index=c.index), c * 0 + 9
    full = R.patterns(_bars(c, v, c.shift(1).bfill()), spy, c.notna(), cover)
    cut = 380
    part = R.patterns(_bars(c[:cut], v[:cut], c.shift(1).bfill()[:cut]), spy[:cut], c[:cut].notna(), cover[:cut])
    for k in R.PATTERNS:
        pd.testing.assert_frame_equal(full[k][:cut], part[k])


def test_peers_are_the_same_decile_on_the_same_day():
    x = pd.DataFrame([[1.0, 3.0, 10.0]])
    d = pd.DataFrame([[0.0, 0.0, 5.0]])
    assert R.against_peers(x, d).iloc[0].tolist() == pytest.approx([-1.0, 1.0, 0.0])

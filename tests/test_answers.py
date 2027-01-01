"""Six questions, six answers (barstore/intel/answers.py)."""
import numpy as np
import pandas as pd
import pytest

from barstore.intel import answers as A


def prices(path):
    c = 100 * np.cumprod(1 + np.array(path, float))[:, None]
    return {"open": np.vstack([c[:1], c[:-1]]), "high": c * 1.0, "low": c * 1.0}, np.cumsum(path)[:, None].astype(float)


def test_a_large_move_needs_both_sizes():
    up = [0.0] * 5 + [.03] * 5 + [0.0] * 5                              # 16% in five sessions
    w, own = prices(up)
    row = lambda sd: A.follow(w, own, np.full(own.shape, sd), np.array([4]), np.array([0]), horizons=(5,))
    assert row(.01)["up_5"][0] == 1 and row(.01)["dn_5"][0] == 0
    assert row(.05)["up_5"][0] == 0                                     # usual for this stock
    w2, own2 = prices([0.0] * 5 + [.012] * 5 + [0.0] * 5)
    assert A.follow(w2, own2, np.full(own2.shape, .002), np.array([4]), np.array([0]), horizons=(5,))["up_5"][0] == 0       # unusual, but only 6%
    assert A.follow(w, own * 0, np.full(own.shape, .01), np.array([4]), np.array([0]), horizons=(5,))["up_5"][0] == 0       # the market did it


def test_when_and_dip():
    w, own = prices([0.0] * 5 + [-.02, .05, .05, .05, -.01] + [0.0] * 5)
    r = A.follow(w, own, np.full(own.shape, .01), np.array([4]), np.array([0]), horizons=(5,))
    assert r["when_5"][0] == pytest.approx(4 / 5) and r["dip_5"][0] == 1 and r["pop_5"][0] == 0


def test_an_unfinished_holding_time_has_no_answer():
    w, own = prices([.01] * 10)
    r = A.follow(w, own, np.full(own.shape, .01), np.array([7]), np.array([0]), horizons=(5,))
    assert all(np.isnan(v[0]) for v in r.values())


def test_targets_read_nothing_after_the_horizon():
    p = np.random.default_rng(0).normal(0, .02, 60)
    w, own = prices(p)
    q = p.copy()
    q[21:] = .1
    w2, own2 = prices(q)
    a, b = (A.follow(x, o, np.full(o.shape, .02), np.array([10]), np.array([0]), horizons=(5, 10)) for x, o in ((w, own), (w2, own2)))
    assert all(np.allclose(a[k], b[k]) for k in a)


def test_the_closest_cases_come_first_and_one_for_each_stock_and_month():
    X = np.array([[0, 0], [0.1, 0], [0.1, 0.01], [5, 5], [6, 6], [7, 7]], "float32")
    X = np.vstack([X, np.full((40, 2), 50, "float32")])
    i = A.nearest(X, np.array([[0, 0]], "float32"), np.r_[1, 2, 2, 3, 4, 5, np.arange(10, 50)], k=3)
    assert i[0].tolist() == [0, 1, 3]


def test_hindsight_finds_the_low_and_the_peak():
    from barstore.intel import research as R
    r = np.r_[np.full(20, -.002), np.full(15, .025), np.full(30, -.001)]
    c, own = 100 * np.cumprod(1 + r), np.cumsum(r)
    w = R.waves_of(c, own, np.full(len(c), .01), 21)
    assert w[0] == (19, 34) and len(w) == 1
    assert R.waves_of(1 / c, -own, np.full(len(c), .01), 21) == []


def test_moments_of_a_wave():
    from barstore.intel import lifecycle as W, research as R
    g = [0, 1, 1, 2, 3, 3, 3, 5, 3, 4, 6]
    z = pd.DataFrame({"sid": ["a"] * 11 + ["b"] * 2, "micro_up_stage": g + [3, 3], "micro_up_size": [0, 0, 0, .1, .2, .3, .9, .9, 2, 2, 2, 0, 0.]})
    m = {k: np.flatnonzero(v).tolist() for k, v in R.moments(z, "micro", "up").items()}
    assert m["formation"] == [1] and m["ignition"] == [3] and m["continuation"] == [4, 8, 11] and m["resumption"] == [8] and m["exhaustion"] == [9] and m["failure"] == [10]
    assert m["acceleration"][0] == 6 and W.DECAY == 5

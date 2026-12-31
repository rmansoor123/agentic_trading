import numpy as np
import pandas as pd

from barstore import waves as W


def make(drift=0.0, last=60, n=1100, seed=1):
    rng = np.random.default_rng(seed)
    mk = rng.normal(0.0004, 0.008, n)
    own = rng.normal(0, 0.012, (n, 3)); own[:, 1:] *= [1, 2.5]
    own[-last:, 0] += drift                                          # only the first stock gets a wave
    idx = [f"d{i:04d}" for i in range(n)]
    c = pd.DataFrame(100 * np.cumprod(1 + mk[:, None] + own, 0), idx, ["A", "B", "C"])
    return c, pd.Series(100 * np.cumprod(1 + mk), idx), pd.DataFrame(1e6, idx, c.columns)


def test_a_planted_wave_is_found_with_its_length_both_ways():
    for s in (1, -1):
        c, spy, v = make(s * 0.012)
        m = W.measure(c, spy); x = m["medium"]
        assert x["wave"][-1, 0] == s and x["length"][-1, 0] == 60 and abs(x["z"][-1, 0]) > 3
        way, st = W.stages(m, c, v)
        assert way[-1, 0] == s and W.STAGES[st[-1, 0]] in ("Expanding", "Accelerating")


def test_no_day_looks_ahead():
    c, spy, v = make(0.012)
    full, cut = W.measure(c, spy), W.measure(c.iloc[:-15], spy.iloc[:-15])
    for k in W.BANDS:
        assert np.array_equal(full[k]["wave"][:-15], cut[k]["wave"])
    a, b = W.stages(full, c, v), W.stages(cut, c.iloc[:-15], v.iloc[:-15])
    assert np.array_equal(a[1][:-15], b[1]) and np.array_equal(a[0][:-15], b[0])


def test_a_move_of_the_whole_market_is_not_a_wave():
    c, spy, _ = make()
    up = spy.copy(); f = np.ones(len(spy)); f[-60:] = np.cumprod(np.full(60, 1.01)); up *= f
    wobble = 1 + np.random.default_rng(3).normal(0, 0.003, len(up))
    same = pd.DataFrame({"A": up * 1.0, "B": up * wobble})
    assert (W.measure(same, up)["medium"]["wave"][-1] == 0).all()


def test_drivers_and_odds():
    assert W.driver(0.30, 0.20, 0.05) == "earnings" and W.driver(0.30, 0.02, 0.2) == "industry" and W.driver(0.3, 0.1, 0.1) == "earnings and industry"
    assert W.driver(-0.3, -0.2, 0.0) == "earnings" and W.driver(0.3, -0.1, 0.02) == "its own story" and W.driver(0, 0, 0) == "unclear"
    t = W.odds_table(); calm, wild = W.odds(t, 0.01), W.odds(t, 0.05)
    assert calm["low"] < 0 < calm["high"] < wild["high"] and calm["up20"] < wild["up20"] and calm["down10"] < wild["down10"] and W.odds(t, float("nan")) is None

import numpy as np
import pandas as pd
import pytest

from barstore import technicals as T

N = 420


def _w(seed=3, n=N, cols=6):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2024-01-01", periods=n).strftime("%Y-%m-%d")
    c = pd.DataFrame(100 + np.cumsum(rng.normal(0, 1.0, (N, cols)), axis=0)[:n], index=idx, columns=list("ABCDEF")[:cols])
    a, b = np.abs(rng.normal(0, 0.7, (2, N, cols)))[:, :n]
    v = pd.DataFrame(rng.uniform(1e6, 5e6, (N, cols))[:n], index=idx, columns=c.columns)
    return {"close": c, "open": c.shift(1).fillna(100), "high": c + a, "low": c - b, "raw_close": c, "volume": v}


def _all(w):
    return T.setups(w, w["close"].notna())


def test_shorts_are_the_exact_mirror_of_buys():
    w = _w()
    f = {"close": 400 - w["close"], "open": 400 - w["open"], "high": 400 - w["low"], "low": 400 - w["high"]} | {k: w[k] for k in ("raw_close", "volume")}
    a, b = _all(w), _all(f)
    priced = ("rsi_turn", "divergence", "macd_cross", "macd_zero", "stochastic", "cci", "band_return", "adx", "aroon", "donchian", "supertrend", "ichimoku")
    for k in priced:
        assert a[k, 1].to_numpy().sum() > 0, k
        pd.testing.assert_frame_equal(a[k, 1], b[k, -1], obj=k)
        pd.testing.assert_frame_equal(a[k, -1], b[k, 1], obj=k)


def test_nothing_comes_from_the_future():
    full, cut = _all(_w()), _all({k: v.iloc[:360] for k, v in _w().items()})
    for k in cut:
        pd.testing.assert_frame_equal(full[k].iloc[:360], cut[k], obj=str(k))


def test_the_readings_match_their_definitions():
    w = _w()
    m, t = T.measures(w), -1
    c, h, l = w["close"]["A"], w["high"]["A"], w["low"]["A"]
    tp = (c + h + l) / 3
    x = tp.iloc[-20:]
    assert m["cci"]["A"].iloc[t] == pytest.approx((x.iloc[-1] - x.mean()) / (0.015 * (x - x.mean()).abs().mean()))
    assert m["aroon_up"]["A"].iloc[t] == pytest.approx(100 * (25 - int(np.argmax(h.iloc[-26:].to_numpy()[::-1]))) / 25)
    y = c.iloc[-20:]
    assert m["band"]["A"].iloc[t] == pytest.approx((c.iloc[-1] - y.mean() + 2 * y.std(ddof=0)) / (4 * y.std(ddof=0)))
    v = w["volume"]["A"].iloc[-20:]
    assert m["vwap"]["A"].iloc[t] == pytest.approx((x * v).sum() / v.sum())
    assert m["adx"].iloc[60:].to_numpy().min() >= 0 and m["mfi"].iloc[60:].to_numpy().max() <= 100


def test_a_smooth_trend_agrees_and_a_split_changes_nothing():
    w = _w()
    up = pd.DataFrame({"A": 50 * 1.004 ** np.arange(N)}, index=w["close"].index)
    v = up * 0 + 1e6
    t = {"close": up, "open": up, "high": up * 1.004, "low": up * 0.999, "raw_close": up, "volume": v}
    assert T.score(T.measures(t), up)[0]["A"].iloc[-1] >= 8
    assert T.score(T.measures(t), up)[1]["A"].iloc[-1] <= 2
    half = np.where(np.arange(N) < 200, 4.0, 1.0)[:, None]     # four times the price and a quarter of the shares before the split
    s = w | {"raw_close": w["raw_close"] * half, "volume": w["volume"] / half}
    a, b = _all(w), _all(s)
    for k in a:
        pd.testing.assert_frame_equal(a[k], b[k], obj=str(k))


def test_every_setup_has_words():
    assert {k for k, _ in _all(_w())} == set(T.WORDS) == set(T.ORDER)
    x, today = T.latest(_w())
    assert set(T.COLUMNS) <= set(x.columns) and x["t_score"].between(0, 10).all()


def test_every_setup_has_a_result():
    assert set(T.TESTED) == {f"ti_{k}_{s}" for k in T.ORDER for s in ("buy", "short")}

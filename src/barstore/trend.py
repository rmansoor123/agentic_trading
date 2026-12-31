"""Trend in five windows, from closes alone (the user's four rules, 2026-12-30). Up over a window of n sessions needs a close above the n-day average and
that average above where it was n/4 sessions ago. Then one point each: highs climbing, lows climbing (the window's three thirds), ahead of SPY by half the
stock's own normal move, a window high in the last fifth. Strong 3-4 points, medium 2, weak 0-1. Down is the mirror."""
from __future__ import annotations

import numpy as np
import pandas as pd

WINDOWS = {"1M": 21, "2M": 42, "3M": 63, "6M": 126, "12M": 252}
CHECKS = ("average", "slope", "highs", "lows", "relative", "extreme")
NORMAL, NEED = 126, 100                      # sessions behind a stock's normal daily swing against SPY
STRETCHED = 2.0                              # normal months gained in one month


def normal_day(close: pd.DataFrame, spy: pd.Series) -> pd.DataFrame:
    """The usual daily swing against SPY."""
    r = close.pct_change(fill_method=None).sub(spy.pct_change(fill_method=None), axis=0)
    return r.clip(-0.25, 0.25).rolling(NORMAL, min_periods=NEED).std()


def measure(close: pd.DataFrame, spy: pd.Series) -> dict[str, dict[str, pd.DataFrame]]:
    """For each window: `grade` (3 strong up ... -3 strong down, 0 no trend, NaN too new) and each check as +1 (up), -1 (down) or 0."""
    swing, out = normal_day(close, spy), {}
    for name, n in WINDOWS.items():
        avg, third = close.rolling(n).mean(), n // 3
        hi, lo = close.rolling(third).max(), close.rolling(third).min()
        ahead = (close / close.shift(n)).sub(spy / spy.shift(n), axis=0) / (swing * n ** 0.5)
        near = max(n // 5, 4)
        def sign(up, down):
            return up.astype("int8") - down.astype("int8")
        def steps(x):
            a, b = x.shift(third), x.shift(2 * third)
            return sign((x > a) & (a > b), (x < a) & (a < b))
        before = avg.shift(max(n // 4, 3))
        top, bottom = close.rolling(near).max() >= close.rolling(n).max(), close.rolling(near).min() <= close.rolling(n).min()
        c = {"average": sign(close > avg, close < avg), "slope": sign(avg > before, avg < before), "highs": steps(hi), "lows": steps(lo),
             "relative": sign(ahead >= 0.5, ahead <= -0.5)}
        up, down = (c["average"] > 0) & (c["slope"] > 0), (c["average"] < 0) & (c["slope"] < 0)
        def score(s, last):
            return sum((c[k] == s).astype("int8") for k in ("highs", "lows", "relative")) + last.astype("int8")
        def level(p):
            return p.clip(1, 3)
        grade = level(score(1, top)).where(up, 0) - level(score(-1, bottom)).where(down, 0)
        known = close.shift(n).notna() & swing.notna() & close.notna()
        c["extreme"] = top.astype("int8").where(up, 0) - bottom.astype("int8").where(down, 0)
        out[name] = {"grade": grade.astype(float).where(known), **c}
    return out


def stretch(close: pd.DataFrame, spy: pd.Series) -> pd.DataFrame:
    """The last month's gain against SPY in the stock's own normal months."""
    return (close / close.shift(21)).sub(spy / spy.shift(21), axis=0) / (normal_day(close, spy).shift(21) * 21 ** 0.5)


def age(g: dict[str, float], stretched: float | None = None) -> tuple[str, str]:
    """(direction, stage) from the five grades. Stages: emerging, established, stretched, resting, fading, short-lived; ('none', 'none') otherwise."""
    v = {k: (0.0 if g.get(k) is None or np.isnan(g[k]) else float(g[k])) for k in WINDOWS}
    for side, s in (("up", 1), ("down", -1)):
        m1, m2, m3, m6, m12 = (s * v[k] for k in WINDOWS)
        if m1 == 3 and m2 >= 2 and m12 <= 0:
            return side, "emerging"
        if m6 >= 2 and m3 >= 1 and m1 >= 1:
            far = stretched is not None and not np.isnan(stretched) and s * stretched >= STRETCHED
            return side, "stretched" if far else "established"
        if m6 >= 2 and m3 >= 1:
            return side, "resting"
    for side, s in (("up", 1), ("down", -1)):
        m1, m2, m3, m6, m12 = (s * v[k] for k in WINDOWS)
        if (m6 >= 1 or m12 >= 2) and m3 <= 0:
            return side, "fading"
        if m1 >= 2:
            return side, "short-lived"
    return "none", "none"

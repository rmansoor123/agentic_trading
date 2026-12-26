"""Moving-average setups, buys and their mirror shorts, as dates x tickers tables. The Screener shows the last row; the study
(scripts/run_moving_average_study.py) tests every row. Spec docs/superpowers/specs/2026-12-26-moving-averages-design.md."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.lab.trade_plans import atr

LENGTHS = (5, 10, 20, 30, 60, 90, 180, 252)
RISING, TIGHT, STRETCH, TOP = 5, 0.04, 2.5, 0.90


def averages(close: pd.DataFrame) -> dict[int, pd.DataFrame]:
    return {n: close.rolling(n, min_periods=n).mean() for n in LENGTHS}


def recent(x: pd.DataFrame, n: int) -> pd.DataFrame:
    """True where x held on any of the last n sessions, today included."""
    return x.astype("float32").rolling(n, min_periods=1).max() > 0


def straight(x: pd.DataFrame, n: int) -> pd.DataFrame:
    """True where x held on each of the last n sessions, today included."""
    return x.astype("float32").rolling(n, min_periods=n).min() > 0


def setups(w: dict, ok: pd.DataFrame) -> dict[tuple[str, int], pd.DataFrame]:
    c, m = w["close"], averages(w["close"])
    a, rank = atr(w), (m[20] / m[180]).where(ok).rank(axis=1, pct=True)
    six = np.stack([m[n].to_numpy() for n in LENGTHS[:6]])
    tight = pd.DataFrame((six.max(axis=0) - six.min(axis=0)) / c.to_numpy(), index=c.index, columns=c.columns).shift(RISING) <= TIGHT
    out = {}
    for s in (1, -1):
        def over(x, y, s=s):
            return (x > y) if s > 0 else (x < y)

        def turning(n):
            return over(m[n], m[n].shift(RISING))
        reach, edge = (w["low"], c.rolling(20, min_periods=20).max()) if s > 0 else (w["high"], c.rolling(20, min_periods=20).min())
        lined = over(c, m[5])
        for x, y in zip(LENGTHS, LENGTHS[1:]):
            lined &= over(m[x], m[y])
        beyond = over(c, m[5])
        for n in LENGTHS[1:]:
            beyond &= over(c, m[n])
        crossed = over(m[60], m[180]) & ~over(m[60], m[180]).shift(1, fill_value=False) & m[180].shift(1).notna()
        above60 = over(c, m[60])
        fresh = above60 & ~above60.shift(1, fill_value=False) & m[60].shift(1).notna()
        out |= {("lined_up", s): lined,
                ("widest_gap", s): (rank >= TOP) if s > 0 else (rank <= 1 - TOP),
                ("dip", s): over(m[20], m[60]) & over(m[60], m[180]) & turning(20) & ~over(reach, m[20]) & over(c, m[20]),
                ("shakeout", s): over(m[60], m[180]) & turning(60) & fresh & recent(above60.shift(1, fill_value=False), 5),
                ("early_turn", s): over(m[60], m[20]).shift(20, fill_value=False) & over(m[180], m[60]).shift(20, fill_value=False) & over(m[5], m[10]) & over(m[10], m[20]) & turning(20) & above60 & recent(fresh, 3),
                ("big_cross", s): over(m[60], m[180]) & recent(crossed, 5),
                ("snap_back", s): over(m[60], m[180]) & over(c, m[180]) & (s * (m[20] - c) >= STRETCH * a),
                ("coiled", s): tight & beyond & (c == edge)}
    return {k: v & ok for k, v in out.items()}


def turns(w: dict, ok: pd.DataFrame) -> dict[tuple[str, int], pd.DataFrame]:
    """For each length: the price crossing it after a long spell on the other side, and holding it when tested."""
    c, m, out = w["close"], averages(w["close"]), {}
    for n, a in m.items():
        for s in (1, -1):
            beyond, behind = ((c > a), (c < a)) if s > 0 else ((c < a), (c > a))
            touch = (w["low"] <= a) if s > 0 else (w["high"] >= a)
            moving = (a > a.shift(RISING)) if s > 0 else (a < a.shift(RISING))
            out[f"cross {n}", s] = beyond & straight(behind.shift(1, fill_value=False), 20) & ok
            out[f"bounce {n}", s] = beyond & touch & moving & straight(beyond.shift(1, fill_value=False), 10) & ok
    return out

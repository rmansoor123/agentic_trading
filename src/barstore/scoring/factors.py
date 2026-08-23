"""Professional-trader factor math beyond the indicator panel — pure functions."""
from __future__ import annotations

import pandas as pd


def _clean(s: pd.Series) -> pd.Series:
    return pd.Series(s, dtype="float64").dropna().reset_index(drop=True)


def trend_template(closes: pd.Series, mas=(50, 150, 200)) -> float | None:
    """Fraction (0..1) of the 5 Minervini trend-template conditions met:
    price>MA_fast, MA_fast>MA_mid, MA_mid>MA_slow, MA_slow rising, price>MA_slow."""
    c = _clean(closes)
    fast, mid, slow = mas
    if len(c) < slow + 21:
        return None
    ma_fast = c.tail(fast).mean()
    ma_mid = c.tail(mid).mean()
    ma_slow = c.tail(slow).mean()
    ma_slow_prev = c.iloc[-(slow + 21):-21].mean()
    price = c.iloc[-1]
    conds = [price > ma_fast, ma_fast > ma_mid, ma_mid > ma_slow,
             ma_slow > ma_slow_prev, price > ma_slow]
    return sum(bool(x) for x in conds) / len(conds)


def mom_12_1(closes: pd.Series, window: int = 252, skip: int = 21) -> float | None:
    """12-1 momentum: return from `window` bars ago to `skip` bars ago (skips the
    most recent month, the standard cross-sectional momentum factor)."""
    c = _clean(closes)
    if len(c) < window + 1:
        return None
    old = c.iloc[-(window + 1)]
    recent = c.iloc[-(skip + 1)]
    if old == 0:
        return None
    return float(recent / old - 1.0)


def vol_vs_avg(volumes: pd.Series, short: int = 20, long: int = 50) -> float | None:
    """Recent short-window average volume ÷ long-window average volume (>1 = rising)."""
    v = _clean(volumes)
    if len(v) < long:
        return None
    long_avg = v.tail(long).mean()
    if long_avg == 0:
        return None
    return float(v.tail(short).mean() / long_avg)

"""Ten patterns said to come before a stock runs, against equally jumpy stocks the same day.
Spec: docs/superpowers/specs/2026-12-25-runner-study-design.md. All tables are dates x tickers."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

RUN, WINDOW, REPEAT = 0.20, 21, 21
HORIZONS = (5, 21, 63)
EARLY = ("coiled_near_high", "quiet_accumulation", "strength_before_price")
NOW = ("breakout", "breakout_from_coil", "power_gap", "earnings_gap", "trend_turn")
COULD = ("already_running", "squeeze")
PATTERNS = (*EARLY, *NOW, *COULD)


@dataclass(frozen=True)
class Bars:
    """open/high/low/close adjusted; volume in shares on today's split basis; raw_close as traded;
    dollar_volume as traded."""
    open: pd.DataFrame
    high: pd.DataFrame
    low: pd.DataFrame
    close: pd.DataFrame
    volume: pd.DataFrame
    raw_close: pd.DataFrame
    dollar_volume: pd.DataFrame


def universe(b: Bars) -> pd.DataFrame:
    dv = b.dollar_volume.rolling(63, min_periods=42).median()
    seen = b.close.notna().rolling(252, min_periods=1).sum()
    return (b.raw_close >= 5) & (dv >= 5e6) & (seen >= 247) & (b.close > 0)


def first_in(x: pd.DataFrame, n: int) -> pd.DataFrame:
    """True where x is true and was not in the n sessions before."""
    return x & ~(x.astype("float32").shift(1).rolling(n, min_periods=1).max() > 0)


def spaced(x: pd.DataFrame, gap: int = REPEAT) -> pd.DataFrame:
    """Keep a firing only when none was KEPT in the `gap` sessions before."""
    out = np.zeros(x.shape, dtype=bool)
    last = np.full(x.shape[1], -10**6)
    v = x.to_numpy()
    for i in range(len(v)):
        k = v[i] & (i - last > gap)
        out[i], last[k] = k, i
    return pd.DataFrame(out, index=x.index, columns=x.columns)


def patterns(b: Bars, spy: pd.Series, beat_day: pd.DataFrame, days_to_cover: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """`beat_day`: true on the first session a report that beat could be traded."""
    c, v = b.close, b.volume
    ret = c / c.shift(1) - 1
    high = c.rolling(252, min_periods=247).max()
    width = c.rolling(20).std() / c.rolling(20).mean()
    pctile = width.rolling(252, min_periods=200).rank(pct=True)
    usual = v.shift(1).rolling(50, min_periods=40).mean()
    up = v.where(ret > 0, 0.0).rolling(50, min_periods=40).sum()
    down = v.where(ret < 0, 0.0).rolling(50, min_periods=40).sum()
    r63, r21, r5 = c / c.shift(63) - 1, c / c.shift(21) - 1, c / c.shift(5) - 1
    rs = c.div(spy, axis=0)
    ma50, ma200 = c.rolling(50, min_periods=45).mean(), c.rolling(200, min_periods=190).mean()
    span = (b.high - b.low).where(b.high > b.low)
    breakout = first_in(c >= high, 63) & (v >= 2 * usual)
    gap = (b.open >= 1.05 * c.shift(1)) & (v >= 3 * usual) & ((c - b.low) / span >= 0.5)
    above = c > ma200
    return {
        "coiled_near_high": (pctile <= 0.10) & (c >= 0.90 * high),
        "quiet_accumulation": (up >= 1.5 * down) & (r63 >= -0.05) & (r63 <= 0.10),
        "strength_before_price": (rs >= rs.rolling(252, min_periods=247).max()) & (c <= 0.97 * high),
        "breakout": breakout,
        "breakout_from_coil": breakout & (pctile.shift(5) <= 0.20),
        "power_gap": gap,
        "earnings_gap": gap & beat_day.reindex_like(gap).fillna(False).astype(bool),
        "trend_turn": first_in(above, 126) & (v >= 1.5 * usual) & (ma50 > ma50.shift(5)),
        "already_running": (r21 >= 0.30) & (c >= 0.95 * high),
        "squeeze": (days_to_cover.reindex_like(c) >= 5) & (r5 >= 0.10)}


def outcomes(b: Bars, uni: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """run / crash (1 or 0) and clipped returns, for universe rows with a full window."""
    entry = b.open.shift(-1).where(b.open.shift(-1) > 0)
    ahead = b.close.iloc[::-1]
    top = ahead.rolling(WINDOW, min_periods=WINDOW).max().iloc[::-1].shift(-1) / entry - 1
    low = ahead.rolling(WINDOW, min_periods=WINDOW).min().iloc[::-1].shift(-1) / entry - 1
    ok = uni & top.notna()
    out = {"run": (top >= RUN).astype("float32").where(ok), "crash": (low <= -RUN).astype("float32").where(ok)}
    for h in HORIZONS:
        r = (b.close.shift(-h) / entry - 1).where(uni)
        out[f"ret_{h}"] = r.clip(r.quantile(0.01, axis=1), r.quantile(0.99, axis=1), axis=0)
    return out


def jumpiness(b: Bars, uni: pd.DataFrame) -> pd.DataFrame:
    """Decile 0-9 of 63-session volatility within the day's universe."""
    vol = (b.close / b.close.shift(1) - 1).clip(-0.5, 0.5).rolling(63, min_periods=50).std().where(uni)
    return np.floor(vol.rank(axis=1, pct=True).mul(10).clip(upper=9.999))


def against_peers(x: pd.DataFrame, decile: pd.DataFrame) -> pd.DataFrame:
    """Each value minus the mean of its day's jumpiness decile."""
    out = pd.DataFrame(np.nan, index=x.index, columns=x.columns, dtype="float32")
    for k in range(10):
        m = decile == k
        out = out.where(~m, x.sub(x.where(m).mean(axis=1), axis=0))
    return out


def daily(x: pd.DataFrame, fired: pd.DataFrame) -> pd.Series:
    return x.where(fired).mean(axis=1).dropna()

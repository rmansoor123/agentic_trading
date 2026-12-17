"""Relative volume against a time-of-day volume curve — pure, no IO.

Intraday volume is U-shaped: heavy at the open, thin at midday, heavy into the close.
Dividing volume-so-far by `avg_daily_volume * elapsed / 390` (a straight line) calls
every normal open a surge and misses real afternoon ones. So the expected volume at a
given minute is `avg_daily_volume * curve(minute)`, where the curve is the measured
cumulative share of a day's volume traded by that minute, averaged over the research
history (data/intraday_hist). Until that history exists the straight line is used and
said so (`curve_source`).

Times are converted to America/New_York so the session is 09:30-16:00 ET in both
standard and daylight time (the vendor's bars are UTC).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

ET = "America/New_York"
SESSION_MINUTES = 390
BUCKET_MINUTES = 5
N_BUCKETS = SESSION_MINUTES // BUCKET_MINUTES        # 78


def session_minute(ts_utc: pd.Series) -> pd.Series:
    """Minutes since 09:30 ET (may be negative or >= 390 outside the session)."""
    local = pd.to_datetime(ts_utc, utc=True).dt.tz_convert(ET)
    return (local.dt.hour * 60 + local.dt.minute) - (9 * 60 + 30)


def cumulative_curve(bars: pd.DataFrame, min_days: int = 20) -> list[float] | None:
    """Mean cumulative share of the regular session's volume by the end of each 5-minute
    bucket (78 values rising to 1.0). `bars`: 1-minute bars with `timestamp` (epoch s)
    or `datetime` (UTC) and `volume`. None when fewer than `min_days` full days."""
    if bars is None or bars.empty:
        return None
    ts = (pd.to_datetime(bars["timestamp"], unit="s", utc=True) if "timestamp" in bars
          else pd.to_datetime(bars["datetime"], utc=True))
    m = session_minute(ts)
    df = pd.DataFrame({"day": ts.dt.tz_convert(ET).dt.date, "m": m.values,
                       "v": pd.to_numeric(bars["volume"], errors="coerce").fillna(0).values})
    df = df[(df["m"] >= 0) & (df["m"] < SESSION_MINUTES)]
    if df.empty:
        return None
    df["b"] = (df["m"] // BUCKET_MINUTES).astype(int)
    per = df.pivot_table(index="day", columns="b", values="v", aggfunc="sum", fill_value=0.0)
    per = per.reindex(columns=range(N_BUCKETS), fill_value=0.0)
    tot = per.sum(axis=1)
    # a full day trades in (nearly) every bucket; half-days and data gaps would skew it
    full = per[(per.gt(0).sum(axis=1) >= int(0.9 * N_BUCKETS)) & (tot > 0)]
    if len(full) < min_days:
        return None
    cum = full.cumsum(axis=1).div(full.sum(axis=1), axis=0)
    return [float(x) for x in cum.mean(axis=0).values]


def average_curves(curves: list[list[float]]) -> list[float] | None:
    good = [c for c in curves if c and len(c) == N_BUCKETS]
    if not good:
        return None
    return [float(x) for x in np.mean(np.array(good), axis=0)]


def expected_fraction(minute: float, curve: list[float] | None) -> float:
    """Share of a normal day's volume expected by `minute` into the session."""
    if minute <= 0:
        return 0.0
    if minute >= SESSION_MINUTES:
        return 1.0
    if not curve:
        return minute / SESSION_MINUTES
    xs = np.arange(0, SESSION_MINUTES + 1, BUCKET_MINUTES)          # 0, 5, ..., 390
    ys = np.concatenate([[0.0], np.asarray(curve, dtype=float)])
    return float(np.interp(minute, xs, ys))

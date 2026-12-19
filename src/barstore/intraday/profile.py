"""Intraday reference frame derived from 1-minute bars — pure, no IO.

This is what makes a live tick interpretable. The stream tells you price and size; only
history tells you whether either is unusual for THIS name at THIS time of day.

The volume-by-time curve is the centrepiece and the reason the current volume signal is
wrong. Intraday volume is U-shaped — roughly a quarter to a third of the day trades in
the first hour, ~20% in the last, and the midday is thin. `VolumeSurge` compares session
volume against `avg_daily_volume * elapsed_fraction`, a LINEAR assumption, so it flags
every normal open as a surge and misses genuine afternoon ones. Comparing against the
measured curve is what turns raw volume into RVOL.

All functions take a frame of 1-minute bars with columns
`datetime, open, high, low, close, volume` and return `None` on insufficient data.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

# Regular session in minutes from midnight, US/Eastern exchange time. EODHD returns
# `datetime` at gmtoffset 0 (UTC); it is converted to America/New_York so the session is
# 09:30-16:00 ET all year (a fixed 13:30-20:00 UTC window is an hour off in winter).
EXCHANGE_TZ = "America/New_York"
SESSION_START_MIN = 9 * 60 + 30
SESSION_END_MIN = 16 * 60
SESSION_MINUTES = SESSION_END_MIN - SESSION_START_MIN      # 390


def _prepare(bars: pd.DataFrame) -> pd.DataFrame | None:
    """Parse timestamps, restrict to the regular session, add day and minute columns."""
    if bars is None or bars.empty or "datetime" not in bars.columns:
        return None
    df = bars.copy()
    dt = pd.to_datetime(df["datetime"], errors="coerce", utc=True)
    df = df[dt.notna()]
    if df.empty:
        return None
    dt = dt[dt.notna()].dt.tz_convert(EXCHANGE_TZ)
    df["_day"] = dt.dt.date.astype(str)
    df["_min"] = dt.dt.hour * 60 + dt.dt.minute
    df = df[(df["_min"] >= SESSION_START_MIN) & (df["_min"] < SESSION_END_MIN)]
    return df if not df.empty else None


def volume_curve(bars: pd.DataFrame, buckets: int = 26,
                 min_days: int = 20) -> list[float] | None:
    """Share of a normal day's volume traded by the end of each bucket — CUMULATIVE.

    Returns `buckets` values rising from ~0 to 1.0, where index i covers the session up
    to minute `(i+1) * 390/buckets`. Default 26 buckets = 15-minute granularity.

    Cumulative rather than per-bucket because the live question is always "how much
    should have traded by now?", which is what RVOL divides by.
    """
    df = _prepare(bars)
    if df is None:
        return None
    n_days = df["_day"].nunique()
    if n_days < min_days:
        return None
    width = SESSION_MINUTES / buckets
    idx = ((df["_min"] - SESSION_START_MIN) / width).astype(int).clip(0, buckets - 1)
    df = df.assign(_b=idx)

    # Normalise each day to its own total first, so a single huge-volume day cannot
    # dominate the shape of the curve.
    per_day = df.groupby(["_day", "_b"])["volume"].sum().unstack(fill_value=0.0)
    per_day = per_day.reindex(columns=range(buckets), fill_value=0.0)
    totals = per_day.sum(axis=1)
    per_day = per_day[totals > 0].div(totals[totals > 0], axis=0)
    if per_day.empty:
        return None
    shape = per_day.mean(axis=0)
    cum = shape.cumsum()
    last = float(cum.iloc[-1])
    return [float(v / last) for v in cum] if last > 0 else None


def expected_volume_fraction(curve: list[float], minutes_into_session: float) -> float:
    """Fraction of a normal day's volume that should have traded by now.

    Linearly interpolated between bucket boundaries. Returns 0 before the open and 1
    after the close, so callers never divide by a nonsense value.
    """
    if not curve:
        return 0.0
    if minutes_into_session <= 0:
        return 0.0
    if minutes_into_session >= SESSION_MINUTES:
        return 1.0
    width = SESSION_MINUTES / len(curve)
    pos = minutes_into_session / width
    i = int(pos)
    if i >= len(curve) - 1:
        return float(curve[-1])
    lo = curve[i - 1] if i > 0 else 0.0
    hi = curve[i]
    return float(lo + (hi - lo) * (pos - i))


def relative_volume(day_volume: float, curve: list[float],
                    minutes_into_session: float, avg_daily_volume: float) -> float | None:
    """RVOL — session volume so far against what this name normally does by this time.

    The single most-watched intraday screening number, and impossible without the curve.
    """
    if not curve or avg_daily_volume <= 0:
        return None
    frac = expected_volume_fraction(curve, minutes_into_session)
    if frac <= 0:
        return None
    return float(day_volume) / (avg_daily_volume * frac)


def intraday_atr(bars: pd.DataFrame, minutes: int = 5,
                 min_days: int = 20) -> float | None:
    """Average true range of `minutes`-length bars, as a fraction of price.

    The unit an intraday stop belongs in — a daily ATR is far too wide for a scalp.
    """
    df = _prepare(bars)
    if df is None or df["_day"].nunique() < min_days:
        return None
    grp = (df["_min"] // minutes)
    agg = df.groupby(["_day", grp]).agg(high=("high", "max"), low=("low", "min"),
                                        close=("close", "last"))
    if len(agg) < 2:
        return None
    prev = agg["close"].shift(1)
    tr = pd.concat([agg["high"] - agg["low"],
                    (agg["high"] - prev).abs(),
                    (agg["low"] - prev).abs()], axis=1).max(axis=1)
    rel = (tr / agg["close"]).replace([np.inf, -np.inf], np.nan).dropna()
    return float(rel.mean()) if len(rel) else None


def opening_range_stats(bars: pd.DataFrame, or_minutes: int = 30,
                        min_days: int = 20) -> dict | None:
    """How this name behaves after its opening range — measured, not assumed.

    `breakout_rate` is the share of days that traded outside the range at all;
    `hold_rate` is the share of those that CLOSED beyond it in the breakout's
    direction. A name that breaks out daily but never holds is a fade, not a breakout,
    and no amount of signal tuning changes that.
    """
    df = _prepare(bars)
    if df is None or df["_day"].nunique() < min_days:
        return None
    or_end = SESSION_START_MIN + or_minutes
    breakouts = holds = days = 0
    widths = []
    for _, g in df.groupby("_day"):
        opening = g[g["_min"] < or_end]
        rest = g[g["_min"] >= or_end]
        if opening.empty or rest.empty:
            continue
        days += 1
        hi, lo = float(opening["high"].max()), float(opening["low"].min())
        if hi <= lo:
            continue
        mid = (hi + lo) / 2.0
        if mid > 0:
            widths.append((hi - lo) / mid)
        close = float(rest["close"].iloc[-1])
        up = float(rest["high"].max()) > hi
        down = float(rest["low"].min()) < lo
        if not (up or down):
            continue
        breakouts += 1
        if (up and close > hi) or (down and close < lo):
            holds += 1
    if days == 0:
        return None
    return {
        "days": days,
        "breakout_rate": breakouts / days,
        "hold_rate": (holds / breakouts) if breakouts else None,
        "avg_or_width_pct": float(np.mean(widths)) if widths else None,
    }


def session_profile(bars: pd.DataFrame, **kw) -> dict | None:
    """Everything the intraday layer needs from one name's 1-minute history."""
    curve = volume_curve(bars, **{k: v for k, v in kw.items()
                                  if k in ("buckets", "min_days")})
    if curve is None:
        return None
    return {
        "volume_curve": curve,
        "intraday_atr_pct": intraday_atr(bars),
        "opening_range": opening_range_stats(bars),
    }

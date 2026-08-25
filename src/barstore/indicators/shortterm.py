"""Short-horizon factors for buckets 0-3 — pure functions over daily OHLCV.

The existing factor library bottoms out at a 21-day return and a 14-day oscillator
period, which is bucket-4 calibration. Nothing here looks back further than ~20 bars,
and most of it looks back 1-10, which is what the 1-3 day and 3-10 day buckets need.

Two groups:
  * ALPHA — short returns, close location, streaks, pullback depth, contraction,
    volume dry-up. These generate leads.
  * REFERENCE FRAME — ADR, prior-day levels, pivots, gap statistics, ATR distance.
    These never generate a lead; they make one interpretable and sizeable, and the
    intraday layer needs them to normalise live ticks against a stock's own history.

Intraday-only constructs (volume-by-time-of-day curve, VWAP, cumulative delta, volume
profile) are deliberately absent — they cannot be derived from daily bars.
"""
from __future__ import annotations

import pandas as pd

_OHLC = ("open", "high", "low", "close")


def _clean(s: pd.Series) -> pd.Series:
    return pd.Series(s, dtype="float64").dropna()


# ---- alpha ---------------------------------------------------------------

def trailing_return(closes: pd.Series, window: int) -> float | None:
    """Simple return over the last `window` bars. Use 1/2/3/5/10 for buckets 2-3."""
    c = _clean(closes)
    if len(c) < window + 1:
        return None
    base = float(c.iloc[-(window + 1)])
    if base == 0:
        return None
    return float(c.iloc[-1]) / base - 1.0


def close_location_value(high: float, low: float, close: float) -> float | None:
    """Where the bar closed within its range, in [-1, 1]. +1 = closed on the high.

    A strong close is the single most useful one-bar tell for the overnight bucket.
    """
    rng = float(high) - float(low)
    if rng <= 0:
        return None
    return (2.0 * (float(close) - float(low)) / rng) - 1.0


def day_streak(closes: pd.Series) -> int:
    """Consecutive up days (+n) or down days (-n). An unchanged close ends the streak."""
    c = _clean(closes)
    if len(c) < 2:
        return 0
    diffs = c.diff().dropna()
    if diffs.empty or diffs.iloc[-1] == 0:
        return 0
    sign = 1 if diffs.iloc[-1] > 0 else -1
    n = 0
    for d in reversed(diffs.tolist()):
        if (d > 0 and sign > 0) or (d < 0 and sign < 0):
            n += 1
        else:
            break
    return n * sign


def pullback_from_high(closes: pd.Series, window: int) -> float | None:
    """Current close relative to the highest close in `window`. 0 at the high, negative below.

    The pullback-in-uptrend setup lives here: a shallow pullback on a strong name is a
    different trade from a deep one.
    """
    c = _clean(closes)
    if len(c) < window:
        return None
    hi = float(c.tail(window).max())
    if hi == 0:
        return None
    return float(c.iloc[-1]) / hi - 1.0


def range_contraction(highs: pd.Series, lows: pd.Series,
                      short: int = 5, long: int = 20,
                      closes: pd.Series | None = None) -> float | None:
    """Recent average range ÷ longer average range. Below 1 = coiling.

    Range contraction preceding expansion is the classic breakout precursor.

    Ranges are normalised by close when `closes` is supplied, which matters on a name
    whose price moved a lot across the window: absolute high-low grows with price even
    at constant percentage volatility, so the raw ratio would read "expanding" on a
    stock that merely went up. Falls back to absolute ranges when closes are absent.
    """
    h, l = _clean(highs), _clean(lows)
    if len(h) < long or len(l) < long:
        return None
    rng = (h - l).dropna()
    if closes is not None:
        c = _clean(closes)
        if len(c) >= long:
            rng = (rng / c.reindex(rng.index)).replace(
                [float("inf"), float("-inf")], pd.NA).dropna()
    if len(rng) < long:
        return None
    long_avg = float(rng.tail(long).mean())
    if long_avg == 0:
        return None
    return float(rng.tail(short).mean()) / long_avg


def volume_dryup(volumes: pd.Series, short: int = 5, long: int = 20) -> float | None:
    """Recent average volume ÷ longer average volume. Below 1 = drying up.

    Volume drying up into a pullback is constructive; expanding into it is not.
    """
    v = _clean(volumes)
    if len(v) < long:
        return None
    long_avg = float(v.tail(long).mean())
    if long_avg == 0:
        return None
    return float(v.tail(short).mean()) / long_avg


# ---- reference frame -----------------------------------------------------

def gap_pct(prior_close: float, open_: float) -> float | None:
    """Overnight gap as a fraction of the prior close."""
    pc = float(prior_close)
    if pc == 0:
        return None
    return float(open_) / pc - 1.0


def average_daily_range_pct(bars: pd.DataFrame, window: int = 20) -> float | None:
    """Mean (high-low)/close over `window` bars — the name's typical daily travel.

    Sets realistic intraday targets: a 5% target on a 1.5% ADR name is fantasy.
    """
    if bars is None or len(bars) < window or not all(c in bars for c in _OHLC):
        return None
    b = bars.tail(window)
    rng = (b["high"].astype(float) - b["low"].astype(float)) / b["close"].astype(float)
    rng = rng.replace([float("inf"), float("-inf")], pd.NA).dropna()
    return float(rng.mean()) if len(rng) else None


def prior_day_levels(bars: pd.DataFrame) -> dict | None:
    """Previous session's high, low and close — the levels intraday price reacts to."""
    if bars is None or len(bars) < 2:
        return None
    prev = bars.iloc[-2]
    return {"pdh": float(prev["high"]), "pdl": float(prev["low"]), "pdc": float(prev["close"])}


def floor_pivots(high: float, low: float, close: float) -> dict:
    """Classic floor-trader pivots from the prior session."""
    p = (float(high) + float(low) + float(close)) / 3.0
    rng = float(high) - float(low)
    return {"p": p,
            "r1": 2 * p - float(low), "s1": 2 * p - float(high),
            "r2": p + rng, "s2": p - rng}


def atr_distance(price: float, level: float, atr: float) -> float | None:
    """Distance from `level` in ATR units — how far a move is in this name's own terms.

    This is what makes a threshold portable: 0.2% means something different on a
    $900 stock with a 1.2% daily range than on a biotech with an 8% one.
    """
    if not atr:
        return None
    return (float(price) - float(level)) / float(atr)


def gap_stats(bars: pd.DataFrame, threshold: float = 0.01, window: int = 252) -> dict | None:
    """How this name behaves on gaps: how often it gaps, and whether gaps continue or fade.

    `continuation_rate` is the share of gap days that closed beyond their open in the
    gap's direction — gap-and-go versus gap-and-fade, measured rather than assumed.
    """
    if bars is None or len(bars) < 2 or not all(c in bars for c in _OHLC):
        return None
    b = bars.tail(window).reset_index(drop=True)
    gaps, conts = 0, 0
    for i in range(1, len(b)):
        pc = float(b.at[i - 1, "close"])
        if pc == 0:
            continue
        g = float(b.at[i, "open"]) / pc - 1.0
        if abs(g) < threshold:
            continue
        gaps += 1
        moved = float(b.at[i, "close"]) - float(b.at[i, "open"])
        if (g > 0 and moved > 0) or (g < 0 and moved < 0):
            conts += 1
    considered = len(b) - 1
    return {"gap_count": gaps,
            "gap_rate": (gaps / considered) if considered else None,
            "continuation_rate": (conts / gaps) if gaps else None}

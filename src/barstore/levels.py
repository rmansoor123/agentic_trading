"""Potential trading levels for any ticker at any horizon — pure, no IO.

A lead carries entry, stop and target. A ticker that matched no setup carries nothing,
which makes the research report unable to answer the obvious question: "if I did take
this, where would the levels be?"

This answers that WITHOUT implying a recommendation. The levels are derived from
structure and volatility exactly as the setups derive them, so what you see here is
what the system would use — but no setup matched, and the caller must say so.

Construction, per horizon:

* STOP is the tighter of the horizon's own ATR band and the recent swing low. Short
  horizons get structure (a swing low is a real level that a 2-day trade can respect);
  long horizons get the wider ATR band, because a 6-month thesis cannot be run on a
  2-day stop.
* TARGET is capped at what the horizon can plausibly travel — expected movement scales
  with ATR * sqrt(bars) — and pulled in to the nearest overhead structure when that
  sits closer. A target beyond resistance the price has to clear first is a wish.
* RISK % is reported because R:R alone hides it: 2.5 R:R on a 22% stop is not the same
  trade as 2.5 R:R on a 3% stop, and only one of them is sizeable.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from . import horizons as H

# Trading days used to scale the reachable target per bucket — the midpoint of each
# holding window, or a representative hold for the open-ended one.
HORIZON_BARS = {2: 2, 3: 5, 4: 15, 5: 42, 6: 95, 7: 189}

# Beyond this the level is not a trade plan, it is a story. Reported, but flagged.
MAX_SANE_RISK_PCT = 0.15


@dataclass
class Levels:
    bucket: int
    horizon: str
    entry: float
    stop: float
    target: float
    rr: float | None
    risk_pct: float
    risk_atr: float
    reward_atr: float
    stop_basis: str          # "swing_low" | "atr_band"
    target_basis: str        # "resistance" | "horizon_cap"
    warning: str | None


def _rr(entry: float, stop: float, target: float) -> float | None:
    risk = entry - stop
    return (target - entry) / risk if risk > 0 else None


def levels_for_bucket(bucket: int, close: float, atr: float,
                      swing_low: float | None = None,
                      resistance: float | None = None,
                      reward_cap_mult: float = 2.5) -> Levels | None:
    """Levels for one horizon. None when price or volatility are unusable."""
    if not close or not atr or close <= 0 or atr <= 0:
        return None
    h = H.get(bucket)
    stop_mult = h.stop_atr[0]

    atr_stop = close - stop_mult * atr
    stop, basis = atr_stop, "atr_band"
    # Structure wins only when it is TIGHTER — a swing low further away than the ATR
    # band would widen the stop past what the horizon can pay for.
    if bucket <= 4 and swing_low and swing_low < close:
        structural = swing_low - 0.25 * atr
        if structural > atr_stop:
            stop, basis = structural, "swing_low"

    bars = HORIZON_BARS.get(bucket, 21)
    reachable = min(reward_cap_mult * stop_mult, math.sqrt(bars))
    target, t_basis = close + reachable * atr, "horizon_cap"
    if bucket <= 4 and resistance and close < resistance < target:
        target, t_basis = resistance, "resistance"

    if stop >= close or target <= close:
        return None
    risk_pct = (close - stop) / close
    warning = None
    if risk_pct > MAX_SANE_RISK_PCT:
        warning = f"stop is {risk_pct*100:.0f}% away — position size shrinks accordingly"
    rr = _rr(close, stop, target)
    if rr is not None and rr < 1.0:
        warning = ((warning + "; ") if warning else "") + \
            "reward is smaller than risk — the nearest resistance is too close"

    return Levels(bucket=bucket, horizon=h.label, entry=close, stop=stop, target=target,
                  rr=rr, risk_pct=risk_pct,
                  risk_atr=(close - stop) / atr, reward_atr=(target - close) / atr,
                  stop_basis=basis, target_basis=t_basis, warning=warning)


def all_levels(close: float, atr: float, swing_low: float | None = None,
               resistance: float | None = None, buckets=(2, 3, 4, 5, 6, 7)) -> list[Levels]:
    """Levels across every batch horizon, cheapest way to see how the trade changes."""
    out = []
    for b in buckets:
        lv = levels_for_bucket(b, close, atr, swing_low, resistance)
        if lv is not None:
            out.append(lv)
    return out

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


# ---- trading zones -------------------------------------------------------

@dataclass
class Zone:
    """A price RANGE, not a point. Nobody fills a whole position at one price."""
    kind: str                 # "buy" | "stop" | "target"
    low: float
    high: float
    anchor: str               # what structure defines it
    note: str | None = None


@dataclass
class ZonePlan:
    zones: list[Zone]
    entry_mid: float
    stop_trigger: float
    risk_pct: float
    rr_t1: float | None
    rr_t2: float | None
    posture: str              # "buy the zone" | "wait for pullback" | "no tradeable zone"
    warnings: list[str]


def _support_stack(close, swing_low, ma50, prior_low, atr):
    """Support levels below price, nearest first, labelled.

    Multiple structures often cluster; the nearest one below spot anchors the buy zone
    and the STACK is what a trader actually reads — a swing low sitting on a moving
    average is a stronger floor than either alone.
    """
    out = []
    for value, name in ((swing_low, "10-day swing low"), (ma50, "50-DMA"),
                        (prior_low, "prior-day low")):
        # Same rule as resistance: a level inside one ATR is noise, and a stop placed
        # under it sits inside a single day's range.
        if value and value < close - atr:
            out.append((float(value), name))
    return sorted(out, key=lambda x: -x[0])


def _resistance_stack(close, high_20, ma50, ma200, prior_high, atr):
    """Overhead levels, nearest first — but only ones far enough to be a target.

    A level inside one ATR is not resistance, it is where the stock trades tomorrow.
    Including yesterday's high made AMZN read "no tradeable zone" because that high sat
    $0.99 above spot on a $5.94 ATR, which produced an R:R of 0.54 against a real one
    near 3.
    """
    out = []
    for value, name in ((high_20, "20-day high"), (ma50, "50-DMA"),
                        (ma200, "200-DMA"), (prior_high, "prior-day high")):
        if value and value > close + atr:
            out.append((float(value), name))
    return sorted(out, key=lambda x: x[0])


def trading_zones(close: float, atr: float, swing_low: float | None = None,
                  high_20: float | None = None, ma50: float | None = None,
                  ma200: float | None = None, prior_low: float | None = None,
                  prior_high: float | None = None,
                  extended_pct: float = 0.12) -> ZonePlan | None:
    """Buy / stop / target ZONES anchored to structure, with the posture named.

    Three postures, because "here are some levels" is not advice a trader can act on:

    * BUY THE ZONE — price sits at or just above support, so the zone spans support to
      spot and can be entered now.
    * WAIT FOR PULLBACK — price is extended above its nearest support (the stop would
      have to be absurdly wide). The zone is where a retest WOULD be, and entering here
      means paying several times the risk for the same target.
    * NO TRADEABLE ZONE — the nearest resistance is closer than a sane stop, so reward
      is smaller than risk before the trade starts.
    """
    if not close or not atr or close <= 0 or atr <= 0:
        return None
    supports = _support_stack(close, swing_low, ma50, prior_low, atr)
    resistances = _resistance_stack(close, high_20, ma50, ma200, prior_high, atr)
    if not supports:
        # Everything is inside one ATR — price is sitting on its own support. Fall back
        # to an ATR-derived floor rather than reporting nothing.
        supports = [(close - 1.5 * atr, "1.5 ATR below spot")]

    support, support_name = supports[0]
    # A support cluster: anything within half an ATR of the nearest one reinforces it.
    cluster = [n for v, n in supports if abs(v - support) <= 0.5 * atr]
    anchor = " + ".join(cluster) if len(cluster) > 1 else support_name

    stop_trigger = support - 0.5 * atr
    distance = (close - support) / close
    warnings: list[str] = []

    if distance > extended_pct:
        posture = "wait for pullback"
        buy_low, buy_high = support, min(close, support + 2 * atr)
        warnings.append(
            f"price is {distance*100:.0f}% above its nearest support — entering here "
            f"risks {((close - stop_trigger) / close)*100:.0f}% for the same target")
    else:
        posture = "buy the zone"
        buy_low, buy_high = support, close

    entry_mid = (buy_low + buy_high) / 2
    risk_pct = (entry_mid - stop_trigger) / entry_mid if entry_mid else 0.0

    zones = [Zone("buy", buy_low, buy_high, anchor),
             Zone("stop", stop_trigger, support,
                  f"0.5 ATR below {support_name}",
                  "a stop inside the support band is inside daily noise")]

    if not resistances:
        # At or near a high, so nothing overhead survives the filter. A plan without a
        # target is not a plan — project a measured move and label it as such, since it
        # is derived rather than observed. BE closed AT its 20-day high and produced no
        # targets at all before this.
        resistances = [(close + 2 * atr, "measured move (no overhead structure)"),
                       (close + 4 * atr, "extended measured move")]
    t1 = resistances[0] if resistances else None
    t2 = resistances[1] if len(resistances) > 1 else None
    if t1:
        zones.append(Zone("target", t1[0], t1[0], t1[1], "first overhead level"))
    if t2:
        zones.append(Zone("target", t2[0], t2[0], t2[1], "second target"))

    risk = entry_mid - stop_trigger
    rr1 = (t1[0] - entry_mid) / risk if t1 and risk > 0 else None
    rr2 = (t2[0] - entry_mid) / risk if t2 and risk > 0 else None

    if rr1 is not None and rr1 < 1.0:
        posture = "no tradeable zone"
        warnings.append(
            f"nearest resistance ({t1[1]}) is closer than the stop — reward is smaller "
            "than risk before the trade starts")
    if risk_pct > MAX_SANE_RISK_PCT:
        warnings.append(f"stop is {risk_pct*100:.0f}% from the entry zone — size accordingly")
    # A buy zone spanning more than ~3 ATR is not a zone, it is a shrug: entering at the
    # top means paying several times the risk of entering at the bottom for one target.
    if (buy_high - buy_low) > 3 * atr:
        warnings.append(
            f"the buy zone spans {(buy_high - buy_low) / atr:.1f} ATR — entering near "
            f"{buy_high:.2f} risks far more than entering near {buy_low:.2f}; scale in")

    return ZonePlan(zones=zones, entry_mid=entry_mid, stop_trigger=stop_trigger,
                    risk_pct=risk_pct, rr_t1=rr1, rr_t2=rr2,
                    posture=posture, warnings=warnings)

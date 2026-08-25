"""Four deterministic intraday signals + an engine. Each fires once per condition/day."""
from __future__ import annotations

from dataclasses import dataclass, field

from .leads import Lead
from .state import IntradayState

_SESSION_LEN = 6.5 * 3600


@dataclass
class SignalContext:
    entry: float | None = None
    stop: float | None = None
    target: float | None = None
    avg_daily_volume: float = 0.0
    params: dict = field(default_factory=dict)
    # False when the session state was built from a mid-session connect. Signals anchored
    # to the 09:30 open (opening range, volume pace) cannot be computed from partial state
    # and stay disarmed rather than emitting values derived from the connect time.
    anchored_to_open: bool = True


class OpeningRangeBreakout:
    def __init__(self):
        self._fired: set[str] = set()

    def check(self, state: IntradayState, ctx: SignalContext) -> Lead | None:
        if not ctx.anchored_to_open or not state.or_ready or state.last_price is None:
            return None
        p, ts = state.last_price, state.last_ts
        snap = {"or_high": state.or_high, "or_low": state.or_low}
        if p > state.or_high and "long" not in self._fired:
            self._fired.add("long")
            return Lead(state.ticker, ts, "orb", "long", p,
                        f"Broke opening-range high {state.or_high:.2f}", snap)
        if p < state.or_low and "short" not in self._fired:
            self._fired.add("short")
            return Lead(state.ticker, ts, "orb", "short", p,
                        f"Broke opening-range low {state.or_low:.2f}", snap)
        return None


class LevelCross:
    def __init__(self):
        self._fired: set[str] = set()

    def check(self, state: IntradayState, ctx: SignalContext) -> Lead | None:
        p, ts = state.last_price, state.last_ts
        if p is None:
            return None
        if ctx.target is not None and p >= ctx.target and "target" not in self._fired:
            self._fired.add("target")
            return Lead(state.ticker, ts, "level", "long", p,
                        f"Reached target {ctx.target:.2f}", {"target": ctx.target})
        if ctx.stop is not None and p <= ctx.stop and "stop" not in self._fired:
            self._fired.add("stop")
            return Lead(state.ticker, ts, "level", "exit", p,
                        f"Hit stop {ctx.stop:.2f}", {"stop": ctx.stop})
        if ctx.entry is not None and p <= ctx.entry and "entry" not in self._fired:
            self._fired.add("entry")
            return Lead(state.ticker, ts, "level", "long", p,
                        f"Pulled back to entry {ctx.entry:.2f}", {"entry": ctx.entry})
        return None


class VWAPMomentum:
    def __init__(self):
        self._prev_side: str | None = None
        self._mom_fired = False
        self._crossings = 0

    def check(self, state: IntradayState, ctx: SignalContext) -> Lead | None:
        vwap, p, ts = state.vwap, state.last_price, state.last_ts
        if vwap is None or p is None:
            return None
        # Hysteresis: a side flip only registers once price is `band` beyond VWAP, so a
        # price oscillating a few basis points across VWAP no longer emits a lead per tick.
        band = float(ctx.params.get("vwap_band_pct", 0.002))
        if p >= vwap * (1.0 + band):
            side = "above"
        elif p <= vwap * (1.0 - band):
            side = "below"
        else:
            side = self._prev_side          # inside the band: no side change
        lead = None
        max_cross = int(ctx.params.get("vwap_max_crossings", 4))
        if (self._prev_side is not None and side is not None
                and side != self._prev_side and self._crossings < max_cross):
            self._crossings += 1
            if side == "above":
                lead = Lead(state.ticker, ts, "vwap", "long", p,
                            f"Reclaimed VWAP {vwap:.2f}", {"vwap": vwap})
            else:
                lead = Lead(state.ticker, ts, "vwap", "short", p,
                            f"Lost VWAP {vwap:.2f}", {"vwap": vwap})
        self._prev_side = side
        if lead is None and not self._mom_fired:
            mp = ctx.params.get("momentum_pct", 0.03)
            if abs(state.intraday_return) >= mp:
                self._mom_fired = True
                d = "long" if state.intraday_return > 0 else "short"
                lead = Lead(state.ticker, ts, "vwap", d, p,
                            f"Intraday move {state.intraday_return * 100:+.1f}%",
                            {"intraday_return": state.intraday_return})
        return lead


class VolumeSurge:
    def __init__(self):
        self._fired = False

    def check(self, state: IntradayState, ctx: SignalContext) -> Lead | None:
        if not ctx.anchored_to_open or self._fired or ctx.avg_daily_volume <= 0 \
                or state.last_price is None:
            return None
        mult = ctx.params.get("volume_surge_mult", 2.0)
        elapsed = 0.0
        if state.session_open_ts is not None and state.last_ts is not None:
            elapsed = (state.last_ts - state.session_open_ts) / _SESSION_LEN
        expected = ctx.avg_daily_volume * max(elapsed, 0.05)   # floor early-session pace
        if state.day_volume >= mult * expected:
            self._fired = True
            return Lead(state.ticker, state.last_ts, "volume", "long", state.last_price,
                        f"Volume surge: {state.day_volume:,.0f} vs ~{expected:,.0f} expected",
                        {"day_volume": state.day_volume, "expected": expected})
        return None


class SignalEngine:
    """Runs all signals on the current state (caller has already applied the tick)."""

    def __init__(self, signals):
        self.signals = signals

    def on_tick(self, state: IntradayState, ctx: SignalContext) -> list[Lead]:
        out = []
        for s in self.signals:
            lead = s.check(state, ctx)
            if lead is not None:
                out.append(lead)
        return out

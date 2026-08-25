"""Bucket 2 (1-3 day) setups — pure detection, no IO.

The 1-3 day horizon is dominated by SHORT-TERM REVERSAL: returns over the past few
days tend to reverse over the next few (Jegadeesh 1990, Lehmann 1990). That is the
opposite sign to the momentum that drives buckets 4-6, which is exactly why these
live in their own bucket rather than being averaged with them.

Reward is capped far tighter here than at longer horizons. Expected travel over n bars
scales with ATR*sqrt(n), so a 1-3 day trade can reasonably reach ~1.4 ATR, not the
4 ATR a 3-10 day trade can. Thresholds are PROVISIONAL until calibrated.
"""
from __future__ import annotations

from .base import SetupContext, SetupMatch, TradePlan, risk_in_atr

_MIN_BARS = 210


def _f(ctx: SetupContext, name: str) -> float | None:
    v = ctx.indicators.get(name)
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def _min_atr_ok(ctx, p) -> bool:
    """Reject names too quiet to move.

    Range contraction taken to its extreme selects for flatlined price action, not
    coiled springs: FBRX passed every base-breakout gate with an ATR of 0.14% and a
    target 0.36% away. R:R looked fine; the trade was meaningless.
    """
    atr_pct = ctx.indicators.get("atr_pct")
    try:
        return atr_pct is not None and float(atr_pct) >= p.get("min_atr_pct", 0.01)
    except (TypeError, ValueError):
        return False


def _construct(ctx: SetupContext, entry: float, structural_stop: float,
               p: dict) -> TradePlan | None:
    """Stop from structure but capped in width; target scaled to the horizon.

    `max` of the structural stop and the ATR-capped stop takes the TIGHTER of the two:
    at this horizon a stop far below structure consumes the whole move, and a 1-3 day
    trade cannot afford to pay for a swing-sized stop.
    """
    atr = ctx.atr
    capped = entry - p.get("max_stop_atr", 1.0) * atr
    stop = max(structural_stop, capped)
    target = entry + p.get("target_atr", 2.0) * atr
    plan = TradePlan("long", entry, stop, target)
    return plan if plan.is_valid else None


def _gates_pass(ctx: SetupContext, plan: TradePlan, p: dict) -> float | None:
    r_atr = risk_in_atr(plan.entry, plan.stop, ctx.atr)
    if r_atr is None or not (p.get("min_risk_atr", 0.3) <= r_atr <= p.get("max_risk_atr", 1.5)):
        return None
    if plan.rr is None or plan.rr < p.get("min_rr", 1.5):
        return None
    return r_atr


class OversoldBounce:
    """A structurally intact uptrend that sold off hard and closed weak.

    The trend filter is what separates this from catching a falling knife: the name
    must still be above its 200-day with the 50 above the 200. Without it, the setup
    fires on everything in a downtrend, which is where oversold stays oversold.
    """
    name = "oversold_bounce"
    bucket = 2

    def detect(self, ctx: SetupContext) -> SetupMatch | None:
        p = ctx.params_for(self.name)
        if len(ctx.closes) < _MIN_BARS or not ctx.atr:
            return None
        if not _min_atr_ok(ctx, p):
            return None

        ret_3d, rsi, clv = _f(ctx, "ret_3d"), _f(ctx, "rsi"), _f(ctx, "clv")
        ma200, ma_cross = _f(ctx, "ma200"), _f(ctx, "ma_cross")
        px = ctx.last_close
        if None in (ret_3d, rsi, clv, ma200, ma_cross):
            return None

        # gate: the decline must be real, not noise
        if ret_3d > p.get("ret_3d_max", -0.03):
            return None
        # gate: oversold
        if rsi > p.get("rsi_max", 40.0):
            return None
        # gate: closed weak — capitulation rather than an orderly drift
        if clv > p.get("clv_max", -0.20):
            return None
        # gate: trend intact — this is a dip in an uptrend, not a breakdown
        if px <= ma200 or ma_cross <= 0:
            return None

        swing_low = _f(ctx, "swing_low_10")
        if swing_low is None:
            return None
        plan = _construct(ctx, px, swing_low - p.get("stop_atr_buffer", 0.2) * ctx.atr, p)
        if plan is None:
            return None
        r_atr = _gates_pass(ctx, plan, p)
        if r_atr is None:
            return None

        depth = -ret_3d
        strength = sum([
            min(depth / max(p.get("strength_depth_ref", 0.08), 1e-9), 1.0),
            min(max((p.get("rsi_max", 40.0) - rsi) / 20.0, 0.0), 1.0),
            min(max(-clv, 0.0), 1.0),
            min(max(ma_cross / 0.15, 0.0), 1.0),
        ]) / 4.0

        return SetupMatch(
            setup=self.name, direction="long", strength=strength,
            reasons=[
                f"fell {depth * 100:.1f}% over 3 days",
                f"RSI {rsi:.0f} — oversold",
                f"closed weak (CLV {clv:+.2f}) — capitulation, not drift",
                f"trend intact: px {px:.2f} > 200DMA {ma200:.2f}, 50DMA > 200DMA",
                f"R:R {plan.rr:.1f}, risk {r_atr:.2f} ATR",
            ],
            plan=plan,
            detail={"ret_3d": ret_3d, "rsi": rsi, "clv": clv, "ma200": ma200,
                    "risk_atr": r_atr, "reward_atr": plan.reward_per_share / ctx.atr,
                    "rr": plan.rr, "swing_low": swing_low},
        )


class StrongCloseContinuation:
    """An up day that closed on its high, in an uptrend, with volume confirming.

    The thesis is overnight continuation rather than reversal, so it deliberately
    excludes names that are already stretched — a close on the high after an RSI of 80
    is the end of a move, not the start of one.
    """
    name = "strong_close_continuation"
    bucket = 2

    def detect(self, ctx: SetupContext) -> SetupMatch | None:
        p = ctx.params_for(self.name)
        if len(ctx.closes) < _MIN_BARS or not ctx.atr:
            return None
        if not _min_atr_ok(ctx, p):
            return None

        clv, ret_1d, rsi = _f(ctx, "clv"), _f(ctx, "ret_1d"), _f(ctx, "rsi")
        obv, ma50, ma200 = _f(ctx, "obv_slope"), _f(ctx, "ma50"), _f(ctx, "ma200")
        px = ctx.last_close
        if None in (clv, ret_1d, rsi, ma50, ma200):
            return None

        if clv < p.get("clv_min", 0.70):
            return None
        if ret_1d <= p.get("ret_1d_min", 0.0):
            return None
        if not (px > ma50 > ma200):
            return None
        # gate: not already exhausted
        if rsi > p.get("rsi_max", 72.0):
            return None
        # gate: volume confirms, when we have it
        if obv is not None and obv < p.get("obv_min", 0.0):
            return None

        pdl = _f(ctx, "pdl")
        structural = (pdl if pdl is not None else float(ctx.lows.iloc[-1]))
        plan = _construct(ctx, px, structural - p.get("stop_atr_buffer", 0.2) * ctx.atr, p)
        if plan is None:
            return None
        r_atr = _gates_pass(ctx, plan, p)
        if r_atr is None:
            return None

        strength = sum([
            min(max(clv, 0.0), 1.0),
            min(ret_1d / max(p.get("strength_ret_ref", 0.03), 1e-9), 1.0),
            min(max((ma50 / ma200 - 1.0) / 0.15, 0.0), 1.0),
            min(max((p.get("rsi_max", 72.0) - rsi) / 30.0, 0.0), 1.0),
        ]) / 4.0

        return SetupMatch(
            setup=self.name, direction="long", strength=strength,
            reasons=[
                f"closed on the high (CLV {clv:+.2f})",
                f"up {ret_1d * 100:.1f}% on the day",
                f"uptrend: px {px:.2f} > 50DMA {ma50:.2f} > 200DMA {ma200:.2f}",
                f"RSI {rsi:.0f} — strong, not exhausted",
                f"R:R {plan.rr:.1f}, risk {r_atr:.2f} ATR",
            ],
            plan=plan,
            detail={"clv": clv, "ret_1d": ret_1d, "rsi": rsi, "obv_slope": obv,
                    "risk_atr": r_atr, "reward_atr": plan.reward_per_share / ctx.atr,
                    "rr": plan.rr},
        )

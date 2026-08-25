"""Bucket 4 (10-30 day) setups — pure detection, no IO.

This is momentum's home horizon: 12-1 momentum works over 1-6 month holds (Jegadeesh &
Titman 1993), and by 10-30 days the short-term reversal that drives bucket 2 has decayed
out. Both setups here are trend-FOLLOWING; neither buys weakness.

Reward is capped at what ~21 bars can deliver (ATR*sqrt(21) is roughly 4.6 ATR), which
is why the same measured-move logic yields wider targets here than at bucket 3.
Thresholds are PROVISIONAL until calibrated.
"""
from __future__ import annotations

from .base import SetupContext, SetupMatch, TradePlan, risk_in_atr

_MIN_BARS = 260          # a 252-day lookback plus slack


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


def _finish(ctx: SetupContext, entry: float, stop: float, raw_target: float,
            p: dict) -> tuple[TradePlan, float, float] | None:
    """Cap the target to what the horizon can reach, then gate on risk and R:R.

    Capping rather than rejecting keeps a real setup whose first objective was simply
    too far — an unreachable target buys a flattering R:R, which is worse than a poor
    one because it hides.
    """
    # Cap the stop width too: a structural stop below a distant 50DMA can exceed the
    # bucket's risk ceiling and reject an otherwise sound setup. Take the tighter.
    stop = max(stop, entry - p.get("max_risk_atr", 3.0) * ctx.atr)
    reachable = entry + p.get("max_reward_atr", 4.5) * ctx.atr
    plan = TradePlan("long", entry, stop, min(raw_target, reachable))
    if not plan.is_valid:
        return None
    r_atr = risk_in_atr(entry, plan.stop, ctx.atr)
    if r_atr is None or not (p.get("min_risk_atr", 0.8) <= r_atr <= p.get("max_risk_atr", 3.0)):
        return None
    if plan.rr is None or plan.rr < p.get("min_rr", 1.5):
        return None
    return plan, r_atr, plan.reward_per_share / ctx.atr


class MomentumContinuation:
    """A confirmed leader, trending, that has not yet gone parabolic.

    Relative strength is the load-bearing gate: a name rising with the market is not a
    momentum trade, it is beta. `rs_spy > 0` requires it to be outperforming.
    """
    name = "momentum_continuation"
    bucket = 4

    def detect(self, ctx: SetupContext) -> SetupMatch | None:
        p = ctx.params_for(self.name)
        if len(ctx.closes) < _MIN_BARS or not ctx.atr:
            return None
        if not _min_atr_ok(ctx, p):
            return None

        tt, rs, macd = _f(ctx, "trend_template"), _f(ctx, "rs_spy"), _f(ctx, "macd")
        adx, mom21, pb = _f(ctx, "adx"), _f(ctx, "mom_21"), _f(ctx, "pullback_20d")
        ma50, ma200, px = _f(ctx, "ma50"), _f(ctx, "ma200"), ctx.last_close
        if None in (tt, rs, macd, adx, mom21, pb, ma50, ma200):
            return None

        if tt < p.get("trend_template_min", 1.0):
            return None
        if rs <= p.get("rs_spy_min", 0.0):              # must OUTPERFORM, not merely rise
            return None
        if macd <= p.get("macd_min", 0.0):
            return None
        if adx < p.get("adx_min", 20.0):                # trending, not chopping
            return None
        if not (px > ma50 > ma200):
            return None
        # gate: not extended — a shallow pullback is entry, a vertical move is not
        depth = -pb
        if depth > p.get("pullback_max", 0.10):
            return None
        if mom21 > p.get("mom_21_max", 0.40):
            return None

        swing_low = _f(ctx, "swing_low_10")
        structural = min(ma50, swing_low) if swing_low is not None else ma50
        stop = structural - p.get("stop_atr_buffer", 0.25) * ctx.atr
        high_20 = _f(ctx, "high_20") or px
        raw_target = high_20 + p.get("measured_move_mult", 1.0) * (high_20 - structural)

        done = _finish(ctx, px, stop, raw_target, p)
        if done is None:
            return None
        plan, r_atr, rew_atr = done

        strength = sum([
            min(max(rs / 0.20, 0.0), 1.0),
            min(max((adx - 20.0) / 30.0, 0.0), 1.0),
            min(max((ma50 / ma200 - 1.0) / 0.25, 0.0), 1.0),
            1.0 - min(depth / max(p.get("pullback_max", 0.10), 1e-9), 1.0),
        ]) / 4.0

        return SetupMatch(
            setup=self.name, direction="long", strength=strength,
            reasons=[
                f"trend template pass (px > 50DMA {ma50:.2f} > 200DMA {ma200:.2f})",
                f"outperforming SPY by {rs * 100:+.1f}% over 63d",
                f"ADX {adx:.0f} — trending, not chopping",
                f"MACD {macd:+.2f}, 21d momentum {mom21 * 100:+.1f}%",
                f"only {depth * 100:.1f}% off the 20-day high — entry, not exhaustion",
                f"R:R {plan.rr:.1f}, risk {r_atr:.2f} ATR",
            ],
            plan=plan,
            detail={"trend_template": tt, "rs_spy": rs, "macd": macd, "adx": adx,
                    "mom_21": mom21, "pullback": depth, "risk_atr": r_atr,
                    "reward_atr": rew_atr, "rr": plan.rr, "swing_low": swing_low},
        )


class BaseBreakout:
    """A tight base near the 52-week high, with volume and structure confirming.

    Range contraction is what distinguishes a base from a stall: price sitting near
    highs while its range compresses is coiling, while price sitting near highs on a
    widening range is distribution.
    """
    name = "base_breakout"
    bucket = 4

    def detect(self, ctx: SetupContext) -> SetupMatch | None:
        p = ctx.params_for(self.name)
        if len(ctx.closes) < _MIN_BARS or not ctx.atr:
            return None
        if not _min_atr_ok(ctx, p):
            return None

        pct52, contraction = _f(ctx, "pct_52w"), _f(ctx, "range_contraction")
        pb, obv, rs = _f(ctx, "pullback_20d"), _f(ctx, "obv_slope"), _f(ctx, "rs_spy")
        ma50, ma200, px = _f(ctx, "ma50"), _f(ctx, "ma200"), ctx.last_close
        if None in (pct52, contraction, pb, ma50, ma200):
            return None

        if pct52 < p.get("pct_52w_min", 0.85):          # near the highs
            return None
        if contraction > p.get("contraction_max", 0.85):  # base has tightened
            return None
        if -pb > p.get("pullback_max", 0.05):           # sitting AT the highs, not below
            return None
        if not (px > ma50 > ma200):
            return None
        if obv is not None and obv < p.get("obv_min", 0.0):
            return None
        if rs is not None and rs < p.get("rs_spy_min", 0.0):
            return None

        swing_low = _f(ctx, "swing_low_10")
        base_low = swing_low if swing_low is not None else float(ctx.lows.tail(20).min())
        stop = base_low - p.get("stop_atr_buffer", 0.25) * ctx.atr
        high_20 = _f(ctx, "high_20") or px
        # measured move = the height of the base projected from its top
        raw_target = high_20 + p.get("measured_move_mult", 1.0) * (high_20 - base_low)

        done = _finish(ctx, px, stop, raw_target, p)
        if done is None:
            return None
        plan, r_atr, rew_atr = done

        strength = sum([
            min(max((pct52 - 0.85) / 0.15, 0.0), 1.0),
            1.0 - min(contraction / max(p.get("contraction_max", 0.85), 1e-9), 1.0),
            min(max((rs or 0.0) / 0.20, 0.0), 1.0),
            min(max((ma50 / ma200 - 1.0) / 0.25, 0.0), 1.0),
        ]) / 4.0

        return SetupMatch(
            setup=self.name, direction="long", strength=strength,
            reasons=[
                f"{pct52 * 100:.0f}% of the 52-week range — at the highs",
                f"range contracting ({contraction:.2f}x) — a base, not a stall",
                f"only {-pb * 100:.1f}% off the 20-day high",
                f"uptrend: px {px:.2f} > 50DMA {ma50:.2f} > 200DMA {ma200:.2f}",
                f"R:R {plan.rr:.1f}, risk {r_atr:.2f} ATR",
            ],
            plan=plan,
            detail={"pct_52w": pct52, "range_contraction": contraction,
                    "pullback": -pb, "obv_slope": obv, "rs_spy": rs,
                    "risk_atr": r_atr, "reward_atr": rew_atr, "rr": plan.rr,
                    "base_low": base_low},
        )

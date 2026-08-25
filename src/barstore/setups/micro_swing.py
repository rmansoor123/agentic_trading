"""Bucket 3 (3-10 day) setups — pure detection, no IO.

Every threshold read from `ctx.params` is PROVISIONAL: conventional trading numbers,
not values measured against this store. They must be calibrated on history before any
lead built from them is published — otherwise this repeats the mistake of picking
constants and shipping them.
"""
from __future__ import annotations

from ..indicators.shortterm import (pullback_from_high, range_contraction,
                                    volume_dryup, trailing_return)
from .base import SetupContext, SetupMatch, TradePlan, risk_in_atr

_MIN_BARS = 210          # need a 200-day MA plus room


def _sma(closes, n: int) -> float | None:
    if len(closes) < n:
        return None
    return float(closes.tail(n).mean())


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


class PullbackInUptrend:
    """A confirmed uptrend that has pulled back on drying volume and contracting range.

    Entry near support, stop below the recent swing low, target the high it pulled back
    from. The edge hypothesis is continuation — this is a trend-following setup that
    buys weakness, not a reversal setup that buys collapse. The RSI band enforces that
    distinction: too high and there is no pullback, too low and the trend is breaking.
    """
    name = "pullback_in_uptrend"
    bucket = 3

    def detect(self, ctx: SetupContext) -> SetupMatch | None:
        p = ctx.params_for(self.name)
        closes = ctx.closes
        if len(closes) < _MIN_BARS or not ctx.atr:
            return None
        if not _min_atr_ok(ctx, p):
            return None

        # --- gates: trend must be intact -------------------------------
        ma50, ma200 = _sma(closes, 50), _sma(closes, 200)
        px = ctx.last_close
        if ma50 is None or ma200 is None:
            return None
        if not (px > ma200 and ma50 > ma200):
            return None

        # --- gate: pullback is present and modest -----------------------
        pb = pullback_from_high(closes, int(p.get("high_window", 20)))
        if pb is None:
            return None
        depth = -pb                                  # positive number = % off the high
        if not (p["pullback_min"] <= depth <= p["pullback_max"]):
            return None

        # --- gate: supply is drying up, not expanding -------------------
        dry = volume_dryup(ctx.volumes, short=5, long=20)
        if dry is None or dry > p["dryup_max"]:
            return None

        contraction = range_contraction(ctx.highs, ctx.lows, short=5, long=20,
                                        closes=ctx.closes)
        if contraction is None or contraction > p["contraction_max"]:
            return None

        # --- gate: momentum cooled but not broken -----------------------
        rsi = ctx.indicators.get("rsi")
        if rsi is None or not (p["rsi_min"] <= float(rsi) <= p["rsi_max"]):
            return None

        # --- construct the trade ----------------------------------------
        swing_low = float(ctx.lows.tail(int(p.get("swing_low_window", 10))).min())
        prior_high = float(closes.tail(int(p.get("high_window", 20))).max())
        entry = px
        stop = swing_low - p["stop_atr_buffer"] * ctx.atr
        # Measured move, not "back to the old high". The thesis is trend CONTINUATION,
        # so the objective is the prior high plus the pullback's own height. Targeting
        # the prior high alone caps reward at the pullback depth while the stop sits a
        # full ATR-scaled distance below structure — that produced a median R:R of ~0.7
        # across 118 real matches, i.e. structurally unprofitable at any hit rate.
        measured = prior_high + p.get("measured_move_mult", 1.0) * (prior_high - swing_low)

        # ...but cap it at what this holding period can plausibly deliver. Expected
        # travel over n bars scales roughly with ATR*sqrt(n). An uncapped measured move
        # priced a 25% objective on a 3-10 day trade (SIMO), which buys a flattering
        # R:R with an unreachable target — worse than a poor R:R, because it looks
        # better. Capping keeps the trade; only the objective becomes honest.
        reachable = entry + p.get("max_reward_atr", 4.0) * ctx.atr
        target = min(measured, reachable)

        plan = TradePlan("long", entry, stop, target)
        if not plan.is_valid:
            return None

        # --- gate: after capping, is the trade still worth taking? ----------
        if plan.rr is None or plan.rr < p.get("min_rr", 1.5):
            return None

        # --- gate: the stop the structure implies must be sane --------------
        r_atr = risk_in_atr(entry, stop, ctx.atr)
        if r_atr is None or not (p["min_risk_atr"] <= r_atr <= p["max_risk_atr"]):
            return None
        reward_atr = plan.reward_per_share / ctx.atr

        return SetupMatch(
            setup=self.name, direction="long",
            strength=self._strength(depth, dry, contraction, ctx),
            reasons=[
                f"uptrend intact (px {px:.2f} > 200DMA {ma200:.2f}, 50DMA > 200DMA)",
                f"pulled back {depth * 100:.1f}% from the 20-day high",
                f"volume drying up ({dry:.2f}x)",
                f"range contracting ({contraction:.2f}x)",
                f"RSI {float(rsi):.0f} — cooled, not broken",
                f"target {'capped to horizon' if target < measured else '= measured move'}, R:R {plan.rr:.1f}",
            ],
            plan=plan,
            detail={"pullback": depth, "volume_dryup": dry, "contraction": contraction,
                    "rsi": float(rsi), "ma50": ma50, "ma200": ma200,
                    "risk_atr": r_atr, "swing_low": swing_low, "prior_high": prior_high, "measured_target": measured,
                    "rr": plan.rr, "reward_atr": reward_atr,
                    "ret_5d": trailing_return(closes, 5)},
        )

    @staticmethod
    def _strength(depth: float, dry: float, contraction: float, ctx: SetupContext) -> float:
        """Rank matches against each other — never used to decide whether one matched.

        Rewards a shallower pullback, drier volume, tighter range, and a stronger
        long-term trend. Equal-weighted deliberately: there is no evidence yet that
        would justify anything else, and inventing weights is how the old composite
        went wrong.
        """
        p = ctx.params_for(PullbackInUptrend.name)
        span = max(p["pullback_max"] - p["pullback_min"], 1e-9)
        shallow = 1.0 - (depth - p["pullback_min"]) / span        # shallower is better
        dryness = 1.0 - min(dry / max(p["dryup_max"], 1e-9), 1.0)
        tightness = 1.0 - min(contraction / max(p["contraction_max"], 1e-9), 1.0)
        trend = _sma(ctx.closes, 50)
        long_ma = _sma(ctx.closes, 200)
        slope = min(max((trend / long_ma - 1.0) / 0.20, 0.0), 1.0) if long_ma else 0.0
        parts = [max(0.0, min(1.0, x)) for x in (shallow, dryness, tightness, slope)]
        return sum(parts) / len(parts)

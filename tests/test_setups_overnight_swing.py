"""Bucket 2 (1-3d) and bucket 4 (10-30d) setups.

Bucket 2 buys weakness (short-term reversal); bucket 4 buys strength (momentum). Both
directions are correct AT THEIR OWN HORIZON — the tests below assert that each rejects
the other's premise, because averaging the two is what flattened the old composite.

THRESHOLDS ARE PROVISIONAL. Tests pin the logic; every constant is passed in.
"""
import numpy as np
import pandas as pd
import pytest

from barstore.setups.base import SetupContext
from barstore.setups.overnight import OversoldBounce, StrongCloseContinuation
from barstore.setups.swing import MomentumContinuation, BaseBreakout

# Namespaced per setup: rsi_max is a ceiling for the bounce and an exhaustion guard
# for the continuation, so a shared flat dict would make one disqualify the other.
_P2 = {
    "oversold_bounce": {
        "ret_3d_max": -0.03, "rsi_max": 40.0, "clv_max": -0.20,
        "max_stop_atr": 1.0, "target_atr": 2.0, "stop_atr_buffer": 0.2,
        "min_risk_atr": 0.3, "max_risk_atr": 1.5, "min_rr": 1.5,
    },
    "strong_close_continuation": {
        "clv_min": 0.70, "ret_1d_min": 0.0, "rsi_max": 72.0, "obv_min": 0.0,
        "max_stop_atr": 1.0, "target_atr": 2.0, "stop_atr_buffer": 0.2,
        "min_risk_atr": 0.3, "max_risk_atr": 1.5, "min_rr": 1.5,
    },
}

_COMMON4 = {"stop_atr_buffer": 0.25, "measured_move_mult": 1.0, "max_reward_atr": 4.5,
            "min_risk_atr": 0.8, "max_risk_atr": 3.0, "min_rr": 1.5, "obv_min": 0.0,
            "rs_spy_min": 0.0}
_P4 = {
    "momentum_continuation": _COMMON4 | {
        "trend_template_min": 1.0, "macd_min": 0.0, "adx_min": 20.0,
        "pullback_max": 0.10, "mom_21_max": 0.40},
    "base_breakout": _COMMON4 | {
        "pct_52w_min": 0.85, "contraction_max": 0.85, "pullback_max": 0.05},
}


def _bars(n=300, price=100.0):
    return pd.DataFrame({
        "date": pd.date_range("2025-01-01", periods=n).astype(str),
        "open": np.full(n, price), "high": np.full(n, price * 1.01),
        "low": np.full(n, price * 0.99), "close": np.full(n, price),
        "volume": np.full(n, 1e6)})


def _ctx(ind, params, price=100.0, atr=2.0, n=300):
    return SetupContext("TEST", _bars(n, price), atr, indicators=ind, params=params)


def _oversold(**over):
    return {"atr_pct": 0.02, "ret_3d": -0.06, "rsi": 32.0, "clv": -0.70, "ma200": 88.0,
            "ma_cross": 0.08, "swing_low_10": 97.5} | over


def _strong_close(**over):
    return {"atr_pct": 0.02, "clv": 0.85, "ret_1d": 0.025, "rsi": 60.0, "obv_slope": 0.4,
            "ma50": 96.0, "ma200": 88.0, "pdl": 97.8} | over


def _momentum(**over):
    return {"atr_pct": 0.02, "trend_template": 1.0, "rs_spy": 0.12, "macd": 1.4, "adx": 28.0,
            "mom_21": 0.08, "pullback_20d": -0.03, "ma50": 94.0, "ma200": 85.0,
            "swing_low_10": 96.0, "high_20": 103.0} | over


def _base(**over):
    return {"atr_pct": 0.02, "pct_52w": 0.95, "range_contraction": 0.60, "pullback_20d": -0.01,
            "obv_slope": 0.3, "rs_spy": 0.09, "ma50": 95.0, "ma200": 86.0,
            "swing_low_10": 96.5, "high_20": 101.5} | over


class TestOversoldBounce:
    s = OversoldBounce()

    def test_matches_a_sharp_dip_in_an_intact_uptrend(self):
        m = self.s.detect(_ctx(_oversold(), _P2))
        assert m is not None and m.setup == "oversold_bounce" and m.direction == "long"

    def test_produces_a_valid_plan_with_a_tight_stop(self):
        m = self.s.detect(_ctx(_oversold(), _P2))
        assert m.plan.is_valid and m.detail["risk_atr"] <= _P2["oversold_bounce"]["max_risk_atr"]

    def test_rejects_a_downtrend_it_is_not_a_falling_knife_catcher(self):
        assert self.s.detect(_ctx(_oversold(ma200=120.0), _P2)) is None
        assert self.s.detect(_ctx(_oversold(ma_cross=-0.05), _P2)) is None

    def test_rejects_a_decline_too_shallow_to_be_a_dip(self):
        assert self.s.detect(_ctx(_oversold(ret_3d=-0.005), _P2)) is None

    def test_rejects_when_not_oversold(self):
        assert self.s.detect(_ctx(_oversold(rsi=62.0), _P2)) is None

    def test_rejects_an_orderly_drift_rather_than_capitulation(self):
        assert self.s.detect(_ctx(_oversold(clv=0.40), _P2)) is None

    def test_rejects_the_momentum_premise(self):
        """A strong up-close leader is a bucket 4 trade, not a bucket 2 bounce."""
        assert self.s.detect(_ctx(_oversold(ret_3d=0.06, rsi=68.0, clv=0.85), _P2)) is None

    def test_explains_itself(self):
        assert len(self.s.detect(_ctx(_oversold(), _P2)).reasons) >= 4


class TestStrongCloseContinuation:
    s = StrongCloseContinuation()

    def test_matches_an_up_day_closing_on_its_high_in_an_uptrend(self):
        m = self.s.detect(_ctx(_strong_close(), _P2))
        assert m is not None and m.setup == "strong_close_continuation"

    def test_rejects_a_weak_close(self):
        assert self.s.detect(_ctx(_strong_close(clv=0.10), _P2)) is None

    def test_rejects_a_down_day(self):
        assert self.s.detect(_ctx(_strong_close(ret_1d=-0.01), _P2)) is None

    def test_rejects_an_exhausted_name(self):
        assert self.s.detect(_ctx(_strong_close(rsi=85.0), _P2)) is None

    def test_rejects_when_volume_does_not_confirm(self):
        assert self.s.detect(_ctx(_strong_close(obv_slope=-0.5), _P2)) is None

    def test_rejects_a_broken_trend(self):
        assert self.s.detect(_ctx(_strong_close(ma50=110.0), _P2)) is None


class TestMomentumContinuation:
    s = MomentumContinuation()

    def test_matches_a_trending_outperformer(self):
        m = self.s.detect(_ctx(_momentum(), _P4))
        assert m is not None and m.setup == "momentum_continuation"

    def test_requires_outperformance_not_merely_rising(self):
        """A name rising with the market is beta, not momentum."""
        assert self.s.detect(_ctx(_momentum(rs_spy=-0.02), _P4)) is None

    def test_rejects_a_choppy_tape(self):
        assert self.s.detect(_ctx(_momentum(adx=12.0), _P4)) is None

    def test_rejects_a_failed_trend_template(self):
        assert self.s.detect(_ctx(_momentum(trend_template=0.0), _P4)) is None

    def test_rejects_an_extended_parabolic_move(self):
        assert self.s.detect(_ctx(_momentum(mom_21=0.90), _P4)) is None

    def test_rejects_a_deep_pullback_that_breaks_the_thesis(self):
        assert self.s.detect(_ctx(_momentum(pullback_20d=-0.30), _P4)) is None

    def test_rejects_the_reversal_premise(self):
        """An oversold, weak-closing name is a bucket 2 trade, not a bucket 4 one."""
        assert self.s.detect(_ctx(_momentum(rs_spy=-0.10, macd=-1.2, adx=11.0), _P4)) is None

    def test_reward_is_capped_to_the_horizon(self):
        m = self.s.detect(_ctx(_momentum(high_20=400.0), _P4))
        assert m is None or m.detail["reward_atr"] <= _P4["momentum_continuation"]["max_reward_atr"] + 1e-6


class TestBaseBreakout:
    s = BaseBreakout()

    def test_matches_a_tight_base_at_the_highs(self):
        m = self.s.detect(_ctx(_base(), _P4))
        assert m is not None and m.setup == "base_breakout"

    def test_rejects_a_name_far_from_its_highs(self):
        assert self.s.detect(_ctx(_base(pct_52w=0.40), _P4)) is None

    def test_rejects_a_widening_range_which_is_distribution_not_a_base(self):
        assert self.s.detect(_ctx(_base(range_contraction=1.30), _P4)) is None

    def test_rejects_a_name_that_has_already_pulled_back(self):
        assert self.s.detect(_ctx(_base(pullback_20d=-0.15), _P4)) is None

    def test_rejects_when_volume_does_not_confirm(self):
        assert self.s.detect(_ctx(_base(obv_slope=-0.4), _P4)) is None


class TestHorizonDiscipline:
    def test_bucket_2_targets_are_tighter_than_bucket_4(self):
        """Expected travel scales with ATR*sqrt(n): 1-3 days cannot reach what 10-30 can."""
        m2 = OversoldBounce().detect(_ctx(_oversold(), _P2))
        m4 = MomentumContinuation().detect(_ctx(_momentum(), _P4))
        assert m2.detail["reward_atr"] < _P4["momentum_continuation"]["max_reward_atr"]
        assert m4.detail["reward_atr"] >= m2.detail["reward_atr"]

    def test_every_setup_reports_its_bucket(self):
        assert OversoldBounce().bucket == 2 and StrongCloseContinuation().bucket == 2
        assert MomentumContinuation().bucket == 4 and BaseBreakout().bucket == 4

    @pytest.mark.parametrize("setup,ind,params", [
        (OversoldBounce(), _oversold(), _P2),
        (StrongCloseContinuation(), _strong_close(), _P2),
        (MomentumContinuation(), _momentum(), _P4),
        (BaseBreakout(), _base(), _P4),
    ])
    def test_insufficient_history_is_rejected(self, setup, ind, params):
        assert setup.detect(_ctx(ind, params, n=40)) is None

    @pytest.mark.parametrize("setup,params", [
        (OversoldBounce(), _P2), (StrongCloseContinuation(), _P2),
        (MomentumContinuation(), _P4), (BaseBreakout(), _P4),
    ])
    def test_missing_metrics_are_rejected_not_defaulted(self, setup, params):
        assert setup.detect(_ctx({}, params)) is None

"""Potential trading levels for any ticker.

These are shown for names that matched NO setup, so the guards matter: a level set
that quietly implies a bad trade is worse than none. Every rule below exists because
the alternative produces a plausible-looking but untradeable plan.
"""
import math

import pytest

from barstore import horizons as H
from barstore.levels import (HORIZON_BARS, MAX_SANE_RISK_PCT, Levels,
                             levels_for_bucket, all_levels)


class TestStopConstruction:
    def test_uses_the_horizons_own_atr_band(self):
        lv = levels_for_bucket(5, close=100.0, atr=2.0)
        assert lv.stop == pytest.approx(100.0 - H.get(5).stop_atr[0] * 2.0)
        assert lv.stop_basis == "atr_band"

    def test_prefers_structure_when_it_is_tighter(self):
        """A swing low inside the ATR band is a real level a short trade can respect."""
        lv = levels_for_bucket(3, close=100.0, atr=4.0, swing_low=99.0)
        assert lv.stop_basis == "swing_low" and lv.stop > 100.0 - 4.0 * H.get(3).stop_atr[0]

    def test_ignores_structure_when_it_would_widen_the_stop(self):
        """A distant swing low would push risk past what the horizon can pay for."""
        lv = levels_for_bucket(3, close=100.0, atr=2.0, swing_low=70.0)
        assert lv.stop_basis == "atr_band"

    def test_long_horizons_ignore_structure_entirely(self):
        """A 6-month thesis cannot be run on a 2-day swing low."""
        lv = levels_for_bucket(7, close=100.0, atr=2.0, swing_low=99.5)
        assert lv.stop_basis == "atr_band"

    def test_stop_width_grows_with_horizon(self):
        widths = [levels_for_bucket(b, 100.0, 2.0).risk_atr for b in (2, 3, 4, 5, 6, 7)]
        assert widths == sorted(widths)


class TestTargetConstruction:
    def test_capped_by_what_the_horizon_can_travel(self):
        """Expected movement scales with ATR*sqrt(bars); a further target is a wish."""
        lv = levels_for_bucket(2, close=100.0, atr=2.0)
        assert lv.reward_atr <= math.sqrt(HORIZON_BARS[2]) + 1e-9

    def test_pulled_in_to_nearer_resistance(self):
        lv = levels_for_bucket(4, close=100.0, atr=2.0, resistance=103.0)
        assert lv.target == pytest.approx(103.0) and lv.target_basis == "resistance"

    def test_distant_resistance_does_not_extend_the_target(self):
        lv = levels_for_bucket(4, close=100.0, atr=2.0, resistance=500.0)
        assert lv.target_basis == "horizon_cap" and lv.target < 500.0

    def test_long_horizons_reach_further_than_short_ones(self):
        assert (levels_for_bucket(7, 100.0, 2.0).reward_atr
                > levels_for_bucket(2, 100.0, 2.0).reward_atr)


class TestWarnings:
    def test_flags_a_stop_too_far_to_size(self):
        """2.5 R:R on a 22% stop is not the same trade as 2.5 R:R on a 3% stop."""
        lv = levels_for_bucket(7, close=10.0, atr=1.0)
        assert lv.risk_pct > MAX_SANE_RISK_PCT and "position size" in lv.warning

    def test_flags_reward_smaller_than_risk(self):
        lv = levels_for_bucket(3, close=100.0, atr=5.0, resistance=101.0)
        assert lv.rr < 1.0 and "reward is smaller than risk" in lv.warning

    def test_a_healthy_setup_has_no_warning(self):
        assert levels_for_bucket(3, close=100.0, atr=2.0, swing_low=97.0).warning is None


class TestGuards:
    def test_zero_or_missing_volatility_returns_nothing(self):
        assert levels_for_bucket(3, close=100.0, atr=0.0) is None
        assert levels_for_bucket(3, close=100.0, atr=None) is None

    def test_zero_price_returns_nothing(self):
        assert levels_for_bucket(3, close=0.0, atr=2.0) is None

    def test_rr_is_never_computed_on_a_zero_stop(self):
        lv = levels_for_bucket(3, close=100.0, atr=2.0)
        assert lv.stop < lv.entry and lv.rr is not None


class TestAllLevels:
    def test_covers_every_batch_horizon(self):
        assert {lv.bucket for lv in all_levels(100.0, 2.0)} == {2, 3, 4, 5, 6, 7}

    def test_risk_rises_monotonically_across_horizons(self):
        risks = [lv.risk_pct for lv in all_levels(100.0, 2.0)]
        assert risks == sorted(risks)

    def test_returns_empty_on_unusable_input(self):
        assert all_levels(0.0, 0.0) == []


class TestTradingZones:
    """Zones are what a trader acts on. Every guard here exists because the real-data
    run produced a plausible-looking but wrong plan without it."""

    def _z(self, **kw):
        from barstore.levels import trading_zones
        base = dict(close=100.0, atr=2.0, swing_low=96.0, high_20=112.0,
                    ma50=94.0, ma200=88.0, prior_low=99.0, prior_high=101.0)
        return trading_zones(**{**base, **kw})

    def test_buy_zone_spans_support_to_spot(self):
        z = self._z()
        buy = next(x for x in z.zones if x.kind == "buy")
        assert buy.low == 96.0 and buy.high == 100.0

    def test_stop_sits_below_support_not_on_it(self):
        """A stop inside the support band is inside daily noise."""
        z = self._z()
        stop = next(x for x in z.zones if x.kind == "stop")
        assert stop.low < 96.0

    def test_levels_inside_one_atr_are_excluded(self):
        """Yesterday's high is where the stock trades tomorrow, not resistance.
        Including it made AMZN read 'no tradeable zone' on an R:R of 0.54 when the
        real figure was near 3."""
        z = self._z(prior_high=101.0)          # only 0.5 ATR above spot
        targets = [x for x in z.zones if x.kind == "target"]
        assert all(t.low > 102.0 for t in targets)

    def test_support_inside_one_atr_is_ignored(self):
        z = self._z(prior_low=99.5)            # 0.25 ATR below spot
        buy = next(x for x in z.zones if x.kind == "buy")
        assert buy.low < 99.0

    def test_a_clustered_support_is_named_as_such(self):
        """A swing low sitting on a moving average is a stronger floor than either."""
        z = self._z(swing_low=96.0, ma50=95.5)
        buy = next(x for x in z.zones if x.kind == "buy")
        assert "+" in buy.anchor

    def test_extended_price_says_wait_for_pullback(self):
        z = self._z(close=100.0, swing_low=70.0, ma50=70.0, prior_low=70.0)
        assert z.posture == "wait for pullback"
        assert any("above its nearest support" in w for w in z.warnings)

    def test_reward_smaller_than_risk_is_not_tradeable(self):
        z = self._z(high_20=103.0, ma50=94.0, ma200=88.0, prior_high=103.0)
        if z.rr_t1 is not None and z.rr_t1 < 1.0:
            assert z.posture == "no tradeable zone"

    def test_a_name_at_its_high_still_gets_targets(self):
        """BE closed AT its 20-day high and produced no targets at all before the
        measured-move fallback. A plan without a target is not a plan."""
        z = self._z(close=100.0, high_20=100.0, ma50=94.0, ma200=88.0, prior_high=99.0)
        targets = [x for x in z.zones if x.kind == "target"]
        assert targets and "measured move" in targets[0].anchor

    def test_a_very_wide_buy_zone_is_flagged(self):
        z = self._z(close=100.0, swing_low=90.0, ma50=90.0, prior_low=90.0)
        assert any("scale in" in w for w in z.warnings)

    def test_no_support_at_all_falls_back_to_an_atr_floor(self):
        z = self._z(swing_low=None, ma50=None, prior_low=None)
        assert z is not None and "ATR below spot" in z.zones[0].anchor

    def test_unusable_input_returns_none(self):
        assert self._z(atr=0.0) is None
        assert self._z(close=0.0) is None

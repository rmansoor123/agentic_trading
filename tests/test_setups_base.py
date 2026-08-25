"""Setup engine contract — gate, detect, construct.

A setup is a named, recognisable pattern with its own entry/stop/target logic, not a
weighted average of factors. The old composite averaged 27 factors into one number and
ranked the universe by it, which surfaced outliers rather than trades. Here, detection
is boolean: a name either shows the pattern or it does not. Scoring only ranks names
that already matched, and never selects.
"""
import pytest

from barstore.setups.base import SetupMatch, TradePlan, rr_ratio, risk_in_atr


class TestTradePlan:
    def test_long_plan_computes_risk_and_reward_per_share(self):
        p = TradePlan(direction="long", entry=100.0, stop=95.0, target=115.0)
        assert p.risk_per_share == pytest.approx(5.0)
        assert p.reward_per_share == pytest.approx(15.0)

    def test_short_plan_inverts_risk_and_reward(self):
        p = TradePlan(direction="short", entry=100.0, stop=105.0, target=85.0)
        assert p.risk_per_share == pytest.approx(5.0)
        assert p.reward_per_share == pytest.approx(15.0)

    def test_rr_is_reward_over_risk(self):
        p = TradePlan(direction="long", entry=100.0, stop=95.0, target=115.0)
        assert p.rr == pytest.approx(3.0)

    def test_stop_on_the_wrong_side_is_invalid(self):
        assert TradePlan("long", entry=100.0, stop=105.0, target=115.0).is_valid is False
        assert TradePlan("short", entry=100.0, stop=95.0, target=85.0).is_valid is False

    def test_target_on_the_wrong_side_is_invalid(self):
        assert TradePlan("long", entry=100.0, stop=95.0, target=98.0).is_valid is False

    def test_zero_risk_is_invalid_and_does_not_divide_by_zero(self):
        p = TradePlan("long", entry=100.0, stop=100.0, target=115.0)
        assert p.is_valid is False and p.rr is None


class TestRrRatio:
    def test_basic_ratio(self):
        assert rr_ratio(entry=50.0, stop=45.0, target=65.0, direction="long") == pytest.approx(3.0)

    def test_zero_risk_returns_none(self):
        assert rr_ratio(entry=50.0, stop=50.0, target=65.0, direction="long") is None


class TestRiskInAtr:
    def test_expresses_stop_distance_in_atr_units(self):
        assert risk_in_atr(entry=100.0, stop=95.0, atr=2.5) == pytest.approx(2.0)

    def test_zero_atr_returns_none(self):
        assert risk_in_atr(entry=100.0, stop=95.0, atr=0.0) is None


class TestSetupMatch:
    def test_carries_its_reasons_for_explainability(self):
        m = SetupMatch(setup="pullback_in_uptrend", direction="long", strength=0.8,
                       reasons=["above 200DMA", "volume drying up"],
                       plan=TradePlan("long", 100.0, 95.0, 115.0))
        assert m.reasons and all(isinstance(r, str) for r in m.reasons)

    def test_strength_is_clamped_to_unit_interval(self):
        m = SetupMatch("s", "long", 1.7, [], TradePlan("long", 100.0, 95.0, 115.0))
        assert m.strength == 1.0
        assert SetupMatch("s", "long", -0.3, [], TradePlan("long", 100.0, 95.0, 115.0)).strength == 0.0

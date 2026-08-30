"""Regime-conditional factor orientation.

The fallback tests matter most: `down/low` occurred on 4 trading days in five years, so
the scheme must handle a regime it cannot estimate without inventing behaviour for it.
"""
import pytest

from barstore.scoring.regime_specs import (REGIME_ORIENTATION, MIN_FLIP_IC,
                                           orientation_for, applied_flips,
                                           spec_for_regime)
from barstore.scoring.horizon_models import MODEL_SPECS


class TestOrientationFor:
    def test_flips_where_the_evidence_says_to(self):
        """ma_cross is the only factor whose regime dependence survived walk-forward:
        OOS |IC| 0.0077 fixed -> 0.0283 conditional, better in 3 of 4 folds."""
        assert orientation_for("ma_cross", 1, "up/high") == +1
        assert orientation_for("ma_cross", 1, "down/high") == -1
        assert orientation_for("ma_cross", 1, "up/low") == -1

    def test_factors_that_failed_validation_keep_their_base(self):
        """atr_pct, pct_52w and pullback_20d looked strongly regime-dependent in-sample
        and every fold derived the OPPOSITE sign out of sample. They must not flip."""
        for factor in ("atr_pct", "pct_52w", "pullback_20d"):
            for regime in ("up/low", "up/high", "down/high"):
                assert orientation_for(factor, -1, regime) == -1, f"{factor}/{regime}"
                assert orientation_for(factor, +1, regime) == +1, f"{factor}/{regime}"

    def test_factor_without_a_table_keeps_its_base(self):
        assert orientation_for("roe", 1, "down/high") == 1
        assert orientation_for("pe", -1, "up/low") == -1

    def test_unmeasured_regime_falls_back_to_base(self):
        """down/low had 4 days in 5 years — no IC is estimable, so do not pretend."""
        assert orientation_for("ma_cross", 1, "down/low") == 1
        assert orientation_for("ma_cross", -1, "down/low") == -1

    def test_unknown_regime_falls_back_to_base(self):
        assert orientation_for("ma_cross", 1, "unknown/unknown") == 1

    def test_missing_regime_falls_back_to_base(self):
        """Before the benchmark has enough history there is no regime at all."""
        assert orientation_for("ma_cross", 1, None) == 1

    def test_fallback_reproduces_prior_behaviour_exactly(self):
        """With no regime, every factor must resolve to the spec it always had."""
        for spec in MODEL_SPECS.values():
            for name, _cat, base in spec:
                assert orientation_for(name, base, None) == base


class TestTableIntegrity:
    def test_orientations_are_only_plus_or_minus_one(self):
        """A 0 would silently drop the factor and change the composite denominator."""
        for factor, table in REGIME_ORIENTATION.items():
            for regime, o in table.items():
                assert o in (1, -1), f"{factor}/{regime} has orientation {o}"

    def test_every_conditional_factor_is_actually_computed(self):
        """The table may cover factors used by SETUPS (buckets 2-4) as well as by
        composite models — ma_cross and pullback_20d are setup gates, not model
        factors — so the check is against the metric registry, not MODEL_SPECS."""
        from barstore import metrics as M
        unknown = M.unregistered(sorted(REGIME_ORIENTATION))
        assert unknown == (), f"regime table names uncomputed metrics: {unknown}"

    def test_every_table_actually_flips_somewhere(self):
        """A table whose values are all identical is dead weight pretending to be logic."""
        for factor, table in REGIME_ORIENTATION.items():
            assert len(set(table.values())) > 1, f"{factor} never flips"

    def test_regime_keys_are_wellformed(self):
        valid = {f"{t}/{v}" for t in ("up", "down") for v in ("low", "high")}
        for factor, table in REGIME_ORIENTATION.items():
            bad = set(table) - valid
            assert not bad, f"{factor} has unrecognised regimes {bad}"

    def test_flip_threshold_is_at_least_a_normal_factor_ic(self):
        """Flipping on a difference smaller than an ordinary signal is curve-fitting."""
        assert MIN_FLIP_IC >= 0.02


class TestSpecForRegime:
    def test_resolves_a_whole_spec(self):
        out = spec_for_regime(MODEL_SPECS[5], "down/high")
        assert len(out) == len(MODEL_SPECS[5])

    def test_only_the_conditional_factors_change(self):
        base = {n: o for n, _, o in MODEL_SPECS[6]}
        out = {n: o for n, _, o in spec_for_regime(MODEL_SPECS[6], "down/high")}
        changed = {n for n in base if base[n] != out[n]}
        assert changed <= set(REGIME_ORIENTATION)

    def test_categories_are_preserved(self):
        base = {(n, c) for n, c, _ in MODEL_SPECS[7]}
        out = {(n, c) for n, c, _ in spec_for_regime(MODEL_SPECS[7], "up/low")}
        assert base == out

    def test_no_regime_returns_the_spec_unchanged(self):
        assert spec_for_regime(MODEL_SPECS[6], None) == MODEL_SPECS[6]

    @pytest.mark.parametrize("regime", ["up/low", "up/high", "down/high", "down/low"])
    def test_every_regime_produces_a_usable_spec(self, regime):
        out = spec_for_regime(MODEL_SPECS[5], regime)
        assert all(o in (1, -1) for _, _, o in out)


class TestAppliedFlips:
    def test_reports_what_the_current_regime_changes(self):
        flips = applied_flips("down/high")
        assert "ma_cross" in flips and flips["ma_cross"] == -1

    def test_empty_without_a_regime(self):
        assert applied_flips(None) == {}

    def test_unmeasured_regime_reports_nothing(self):
        assert applied_flips("down/low") == {}

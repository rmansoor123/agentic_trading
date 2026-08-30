"""Cross-sectional composite models for buckets 5-7.

These tests pin the properties that the previous composite violated: outlier immunity,
sector neutrality where it matters, honest handling of missing data, and a confidence
that is not circular.
"""
import pytest

from barstore.scoring.horizon_models import (MODEL_SPECS, DEFAULT_WEIGHTS,
                                             rank_normalize, sector_neutral_rank,
                                             score_universe)
from barstore import horizons as H
from barstore import metrics as M


class TestRankNormalize:
    def test_maps_to_minus_one_and_plus_one(self):
        out = rank_normalize({"a": 1.0, "b": 2.0, "c": 3.0})
        assert out["a"] == pytest.approx(-1.0) and out["c"] == pytest.approx(1.0)

    def test_middle_value_is_zero(self):
        assert rank_normalize({"a": 1.0, "b": 2.0, "c": 3.0})["b"] == pytest.approx(0.0)

    def test_ties_share_the_average_position(self):
        out = rank_normalize({"a": 5.0, "b": 5.0, "c": 9.0})
        assert out["a"] == out["b"]

    def test_is_immune_to_outlier_magnitude(self):
        """The whole point: raw z-scores hit |75| on this universe and one artifact
        carried an entire category. A rank does not care how extreme the extreme is."""
        mild = rank_normalize({"a": 1.0, "b": 2.0, "c": 3.0})
        wild = rank_normalize({"a": 1.0, "b": 2.0, "c": 3_000_000.0})
        assert mild == wild

    def test_single_and_empty_inputs(self):
        assert rank_normalize({"a": 1.0}) == {"a": 0.0}
        assert rank_normalize({}) == {}


class TestSectorNeutralRank:
    def _big(self, sector, base):
        return ({f"{sector}{i}": base + i for i in range(12)},
                {f"{sector}{i}": sector for i in range(12)})

    def test_ranks_within_sector_not_across(self):
        v1, s1 = self._big("A", 100.0)     # expensive sector
        v2, s2 = self._big("B", 1.0)       # cheap sector
        out = sector_neutral_rank({**v1, **v2}, {**s1, **s2}, min_sector_size=10)
        # the best name in the expensive sector still scores +1 within its own sector
        assert out["A11"] == pytest.approx(1.0)
        assert out["B11"] == pytest.approx(1.0)

    def test_thin_sectors_fall_back_to_a_global_rank(self):
        """Two names in a sector would otherwise manufacture a +1 and a -1."""
        vals = {"x": 1.0, "y": 2.0, "z": 3.0}
        sectors = {"x": "Tiny", "y": "Tiny", "z": "Tiny"}
        out = sector_neutral_rank(vals, sectors, min_sector_size=10)
        assert out["x"] == pytest.approx(-1.0) and out["z"] == pytest.approx(1.0)

    def test_missing_sector_does_not_raise(self):
        out = sector_neutral_rank({"a": 1.0, "b": 2.0}, {}, min_sector_size=10)
        assert set(out) == {"a", "b"}


def _matrix(n=30):
    """A universe where ticker i is monotonically better on every bucket-5 factor."""
    names = {name for name, _, _ in MODEL_SPECS[5]}
    return {f"T{i}": {name: float(i) for name in names} for i in range(n)}


class TestScoreUniverse:
    def _score(self, matrix, bucket=5, **kw):
        return score_universe(matrix, MODEL_SPECS[bucket], DEFAULT_WEIGHTS[bucket], **kw)

    def test_ranks_monotonically_when_every_factor_agrees(self):
        out = self._score(_matrix())
        assert out["T29"].score > out["T15"].score > out["T0"].score

    def test_scores_stay_within_the_normalised_range(self):
        for r in self._score(_matrix()).values():
            assert -1.0 <= r.score <= 1.0

    def test_negative_orientation_inverts_the_factor(self):
        """Low pe must score well at bucket 7 — cheap is good."""
        m = {f"T{i}": {"pe": float(i + 1)} for i in range(20)}
        out = score_universe(m, [("pe", "value", -1)], {"value": 1.0})
        assert out["T0"].score > out["T19"].score

    def test_missing_category_does_not_drag_the_score_to_zero(self):
        """Dividing by TOTAL weight would penalise a name for data it never had.

        Values are set per ORIENTATION so ticker A ranks best on every factor: a flat
        1.0 would make A the worst on any -1 factor (atr_pct), which tests orientation
        rather than the missing-category arithmetic this is about.
        """
        full = {"A": {n: (1.0 if o > 0 else 0.0) for n, _, o in MODEL_SPECS[5]},
                "B": {n: (0.0 if o > 0 else 1.0) for n, _, o in MODEL_SPECS[5]}}
        partial = {"A": {"mom_12_1": 1.0, "mom_63": 1.0, "mom_126": 1.0},
                   "B": {"mom_12_1": 0.0, "mom_63": 0.0, "mom_126": 0.0}}
        a_full = self._score(full)["A"].score
        # min_coverage off: this asserts the score ARITHMETIC, not the coverage gate
        a_part = self._score(partial, min_coverage=0.0)["A"].score
        assert a_part == pytest.approx(a_full, abs=1e-9)

    def test_coverage_reports_missing_data(self):
        partial = {"A": {"mom_12_1": 1.0}, "B": {"mom_12_1": 0.0}}
        assert self._score(partial, min_coverage=0.0)["A"].coverage < 0.2

    def test_sparsely_covered_names_are_not_ranked_at_all(self):
        """Half the factors missing is missing DATA, not a weak signal — gate, not
        discount. Scoring it anyway is how sparse names ranked as average."""
        partial = {"A": {"mom_12_1": 1.0}, "B": {"mom_12_1": 0.0}}
        assert self._score(partial, min_coverage=0.5) == {}

    def test_thin_coverage_yields_low_confidence_not_middling(self):
        partial = {"A": {"mom_12_1": 1.0}, "B": {"mom_12_1": 0.0}}
        assert self._score(partial, min_coverage=0.0)["A"].confidence < 15

    def test_confidence_is_not_circular(self):
        """The top-ranked name must not be handed high confidence automatically —
        the old composite scored strength by |composite| percentile, which guaranteed
        the extreme name looked certain whether or not anything agreed with it."""
        # every factor disagrees with itself: half positive, half negative
        names = [n for n, _, _ in MODEL_SPECS[5]]
        m = {}
        for i in range(20):
            m[f"T{i}"] = {n: (float(i) if k % 2 == 0 else float(-i))
                          for k, n in enumerate(names)}
        out = self._score(m)
        top = max(out.values(), key=lambda r: r.score)
        assert top.confidence < 80, "conflicting factors must not yield high confidence"

    def test_empty_universe(self):
        assert self._score({}) == {}


class TestSpecIntegrity:
    @pytest.mark.parametrize("bucket", [5, 6, 7])
    def test_every_spec_metric_is_declared_on_its_horizon(self, bucket):
        declared = set(H.get(bucket).required_metrics())
        used = {name for name, _, _ in MODEL_SPECS[bucket]}
        assert used <= declared, f"bucket {bucket} uses undeclared: {used - declared}"

    @pytest.mark.parametrize("bucket", [5, 6, 7])
    def test_every_spec_metric_is_computable(self, bucket):
        used = [name for name, _, _ in MODEL_SPECS[bucket]]
        assert M.unregistered(used) == ()

    @pytest.mark.parametrize("bucket", [5, 6, 7])
    def test_every_category_has_a_weight(self, bucket):
        cats = {cat for _, cat, _ in MODEL_SPECS[bucket]}
        assert cats <= set(DEFAULT_WEIGHTS[bucket])

    @pytest.mark.parametrize("bucket", [5, 6, 7])
    def test_orientations_are_plus_or_minus_one(self, bucket):
        assert all(o in (1, -1) for _, _, o in MODEL_SPECS[bucket])

    def test_value_factors_are_negatively_oriented(self):
        for bucket in (6, 7):
            for name, cat, orient in MODEL_SPECS[bucket]:
                if cat == "value":
                    assert orient == -1, f"{name} in bucket {bucket} should be -1"

    def test_only_composite_buckets_have_models(self):
        composite = {h.id for h in H.HORIZONS if h.method == "composite"}
        assert set(MODEL_SPECS) == composite

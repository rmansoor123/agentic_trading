"""Horizon registry — buckets, boundaries, and the metrics each one declares."""
import pytest

from barstore import horizons as H


class TestBoundaries:
    def test_batch_ranges_are_half_open_and_do_not_overlap(self):
        batch = sorted(H.batch_horizons(), key=lambda h: h.min_days)
        for a, b in zip(batch, batch[1:]):
            assert a.max_days == b.min_days, f"{a.name}->{b.name} leaves a gap or overlap"

    def test_every_holding_period_lands_in_exactly_one_bucket(self):
        for d in (1, 2, 5, 7, 20, 21, 62, 63, 125, 126, 400):
            matches = [h for h in H.batch_horizons() if h.contains(d)]
            assert len(matches) == 1, f"{d}d matched {[m.name for m in matches]}"

    def test_investment_bucket_is_open_ended(self):
        assert H.get("investment").max_days is None
        assert H.get("investment").contains(10_000)

    @pytest.mark.parametrize("days,name", [
        (1, "overnight"), (3, "micro_swing"), (10, "swing"),
        (30, "position"), (100, "extended_position"), (200, "investment"),
    ])
    def test_bucket_for_maps_holding_period_to_bucket(self, days, name):
        assert H.bucket_for(days).name == name


class TestRegistryIntegrity:
    def test_ids_and_names_are_unique(self):
        assert len({h.id for h in H.HORIZONS}) == len(H.HORIZONS)
        assert len({h.name for h in H.HORIZONS}) == len(H.HORIZONS)

    def test_every_horizon_declares_metrics(self):
        for h in H.HORIZONS:
            assert h.metrics, f"{h.name} declares no metrics"

    def test_universal_metrics_are_included_everywhere(self):
        for h in H.HORIZONS:
            req = h.required_metrics()
            for m in H.UNIVERSAL_METRICS:
                assert m in req, f"{h.name} missing universal metric {m}"

    def test_required_metrics_are_deduplicated(self):
        req = H.get(3).required_metrics()
        assert len(req) == len(set(req))

    def test_stop_width_grows_with_horizon(self):
        batch = sorted(H.batch_horizons(), key=lambda h: h.min_days)
        widths = [h.stop_atr[1] for h in batch]
        assert widths == sorted(widths), "stop width must not shrink as horizon grows"

    def test_short_horizons_use_setups_and_long_ones_use_composites(self):
        assert H.get("overnight").method == "setup"
        assert H.get("micro_swing").method == "setup"
        assert H.get("position").method == "composite"
        assert H.get("investment").method == "composite"

    def test_lookup_by_id_and_name_agree(self):
        assert H.get(3) is H.get("micro_swing")

    def test_unknown_key_raises(self):
        with pytest.raises(KeyError):
            H.get("no_such_bucket")


class TestRequiredMetrics:
    def test_union_covers_every_declared_metric(self):
        allm = set(H.required_metrics())
        for h in H.HORIZONS:
            assert set(h.required_metrics()) <= allm

    def test_union_is_deduplicated(self):
        req = H.required_metrics()
        assert len(req) == len(set(req))

    def test_can_scope_to_a_subset(self):
        only3 = H.required_metrics([H.get(3)])
        assert "pullback_20d" in only3
        assert "dividend_yield" not in only3

    def test_batch_only_excludes_intraday_constructs(self):
        batch_metrics = set(H.required_metrics(H.batch_horizons()))
        assert "cum_delta" not in batch_metrics
        assert "rvol" not in batch_metrics

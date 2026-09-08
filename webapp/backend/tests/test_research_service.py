"""Per-ticker research report.

The on-demand guarantee is the load-bearing property: asking about a ticker must not
create a lead, journal anything, or otherwise change state. If research writes, reports
become a second unvalidated lead list competing with the real one.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from research_service import ResearchService, _clean, _passes   # noqa: E402

DATA = os.environ.get("BARSTORE_DATA_DIR",
                      os.path.join(os.path.dirname(__file__), "..", "..", "..", "data"))


@pytest.fixture(scope="module")
def svc():
    return ResearchService(os.path.abspath(DATA))


class TestJsonSafety:
    def test_nan_becomes_null(self):
        assert _clean(float("nan")) is None
        assert _clean(float("inf")) is None

    def test_numpy_scalars_are_converted(self):
        """FastAPI cannot serialise numpy.bool_ or numpy.int64, and its error names
        neither the field nor the type."""
        import numpy as np
        assert _clean(np.bool_(True)) is True
        assert isinstance(_clean(np.int64(5)), int)
        assert isinstance(_clean(np.float64(1.5)), float)

    def test_gate_comparison_returns_a_plain_bool(self):
        import numpy as np
        assert type(_passes(np.float64(1.0), 2.0, "<=")) is bool

    def test_missing_value_yields_none_not_false(self):
        """None means 'not computable', which is different from 'failed'."""
        assert _passes(None, 2.0, "<=") is None
        assert _passes(float("nan"), 2.0, "<=") is None


class TestReport:
    def test_known_ticker_is_in_universe(self, svc):
        assert svc.report("NVDA")["in_universe"] is True

    def test_unknown_ticker_explains_the_gate(self, svc):
        r = svc.report("ZZZZNOTREAL")
        assert r["in_universe"] is False and "gated universe" in r["reason"]

    def test_ticker_is_case_insensitive(self, svc):
        assert svc.report("nvda")["ticker"] == "NVDA"

    def test_evaluates_every_setup(self, svc):
        names = {s["setup"] for s in svc.report("NVDA")["setups"]}
        assert {"oversold_bounce", "strong_close_continuation",
                "pullback_in_uptrend", "momentum_continuation",
                "base_breakout"} <= names

    def test_each_gate_reports_the_actual_value(self, svc):
        """A failure that says only 'no match' does not tell you what to watch for."""
        gates = [g for s in svc.report("NVDA")["setups"] for g in s["gates"]]
        assert gates and all({"metric", "op", "threshold", "value", "passes"} <= set(g)
                             for g in gates)

    def test_ranks_in_every_composite_bucket(self, svc):
        buckets = {c["bucket"] for c in svc.report("NVDA")["composites"]}
        assert buckets == {5, 6, 7}

    def test_composite_rank_is_within_the_universe(self, svc):
        for c in svc.report("NVDA")["composites"]:
            if c.get("ranked"):
                assert 1 <= c["rank"] <= c["universe"]

    def test_reports_all_metrics(self, svc):
        assert len(svc.report("NVDA")["metrics"]) > 40

    def test_evidence_reports_counts_beside_rates(self, svc):
        """An expectancy on 3 trades is a number, not evidence — the caller must see
        which it is."""
        ev = svc.report("NVDA")["evidence"]
        if ev.get("available"):
            assert all("closed" in s for s in ev["setups"])


class TestOnDemandOnly:
    def test_a_report_writes_nothing(self, svc):
        """Research must not journal, cache, or otherwise create state."""
        data = os.path.abspath(DATA)
        before = {f: os.path.getmtime(os.path.join(data, f))
                  for f in os.listdir(data) if f.endswith(".parquet")}
        svc.report("NVDA")
        after = {f: os.path.getmtime(os.path.join(data, f))
                 for f in os.listdir(data) if f.endswith(".parquet")}
        assert before == after, "research modified stored data"

    def test_researching_a_ticker_does_not_make_it_a_lead(self, svc):
        import pandas as pd
        path = os.path.join(os.path.abspath(DATA), "leads_by_bucket.parquet")
        before = len(pd.read_parquet(path))
        svc.report("WMT")
        assert len(pd.read_parquet(path)) == before


class TestPotentialLevels:
    """Levels must appear for every in-universe ticker, lead or not — a report that
    cannot say where the stop would go is not research."""

    def test_levels_are_returned_for_a_non_lead(self, svc):
        r = svc.report("NVDA")
        assert r["levels"], "a non-lead still needs potential levels"

    def test_covers_every_batch_horizon(self, svc):
        assert {l["bucket"] for l in svc.report("NVDA")["levels"]} == {2, 3, 4, 5, 6, 7}

    def test_stop_is_below_entry_and_target_above(self, svc):
        for l in svc.report("NVDA")["levels"]:
            assert l["stop"] < l["entry"] < l["target"]

    def test_risk_percent_rises_with_horizon(self, svc):
        risks = [l["risk_pct"] for l in sorted(svc.report("NVDA")["levels"],
                                               key=lambda x: x["bucket"])]
        assert risks == sorted(risks)

    def test_each_level_states_where_it_came_from(self, svc):
        for l in svc.report("NVDA")["levels"]:
            assert l["stop_basis"] in ("swing_low", "atr_band")
            assert l["target_basis"] in ("resistance", "horizon_cap")

    def test_levels_are_json_safe(self, svc):
        import json
        json.dumps(svc.report("NVDA")["levels"])


class TestTradingZones:
    def test_zones_are_present_for_a_non_lead(self, svc):
        assert svc.report("NVDA")["zones"] is not None

    def test_posture_is_named(self, svc):
        assert svc.report("NVDA")["zones"]["posture"] in (
            "buy the zone", "wait for pullback", "no tradeable zone")

    def test_has_a_buy_and_a_stop_zone(self, svc):
        kinds = {z["kind"] for z in svc.report("NVDA")["zones"]["zones"]}
        assert {"buy", "stop"} <= kinds

    def test_stop_zone_sits_below_the_buy_zone(self, svc):
        z = svc.report("NVDA")["zones"]["zones"]
        buy = next(x for x in z if x["kind"] == "buy")
        stop = next(x for x in z if x["kind"] == "stop")
        assert stop["low"] < buy["low"]

    def test_zones_are_json_safe(self, svc):
        import json
        json.dumps(svc.report("NVDA")["zones"])

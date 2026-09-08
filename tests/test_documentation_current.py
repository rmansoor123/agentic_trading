"""The documentation must not drift from the system.

These are guards, not style checks. A threshold that changes without a decision-log
entry means the only record of WHY it is that value is gone, which defeats the point of
keeping the log at all.
"""
import os
import re

import pytest
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DECISIONS = os.path.join(ROOT, "docs", "DECISIONS.md")


def _decisions() -> str:
    with open(DECISIONS) as fh:
        return fh.read()


def _config() -> dict:
    with open(os.path.join(ROOT, "config.yaml")) as fh:
        return yaml.safe_load(fh)


class TestDecisionLog:
    def test_exists(self):
        assert os.path.exists(DECISIONS), "docs/DECISIONS.md is the record of why every threshold is what it is"

    def test_carries_the_standing_methodology_rules(self):
        t = _decisions().lower()
        for rule in ("out-of-sample", "winsorise", "rank", "negative results", "n_dates"):
            assert rule in t, f"standing rule missing: {rule}"

    def test_records_the_reproduce_commands(self):
        t = _decisions()
        for script in ("calibrate_setups.py", "validate_setups.py", "evaluate_factors.py"):
            assert script in t, f"no way to reproduce findings from {script}"

    def test_every_validated_threshold_is_traceable(self):
        """A value called validated in config must appear in the log with its evidence."""
        t = _decisions()
        for value in ("0.60", "25"):
            assert value in t, f"validated threshold {value} has no decision-log entry"

    def test_negative_findings_are_recorded_not_buried(self):
        t = _decisions().lower()
        for finding in ("no edge", "unstable", "contradicted"):
            assert finding in t, f"negative finding '{finding}' missing — the log must keep them"


class TestGlossaryMatchesTheSystem:
    def test_every_computed_metric_is_documented(self):
        import sys
        sys.path.insert(0, os.path.join(ROOT, "webapp", "backend"))
        sys.path.insert(0, os.path.join(ROOT, "src"))
        from glossary_docs import METRIC_DOCS
        from barstore import horizons as H
        missing = sorted(set(H.required_metrics(H.batch_horizons())) - set(METRIC_DOCS))
        assert missing == [], f"computed but undocumented: {missing}"

    def test_every_configured_setup_is_documented(self):
        import sys
        sys.path.insert(0, os.path.join(ROOT, "webapp", "backend"))
        from glossary_docs import SETUP_DOCS
        cfg = _config()["leads"]["buckets"]
        documented = {s["name"] for v in SETUP_DOCS.values() for s in v}
        configured = {name for b, params in cfg.items() if isinstance(params, dict)
                      for name, v in params.items() if isinstance(v, dict)}
        missing = sorted(configured - documented)
        assert missing == [], f"setups in config with no glossary entry: {missing}"

    def test_every_composite_factor_is_documented(self):
        import sys
        sys.path.insert(0, os.path.join(ROOT, "src"))
        sys.path.insert(0, os.path.join(ROOT, "webapp", "backend"))
        from glossary_docs import METRIC_DOCS
        from barstore.scoring.horizon_models import MODEL_SPECS
        used = {n for spec in MODEL_SPECS.values() for n, _, _ in spec}
        missing = sorted(used - set(METRIC_DOCS))
        assert missing == [], f"composite factors with no glossary entry: {missing}"

    def test_reference_map_covers_every_documentation_layer(self):
        import sys
        sys.path.insert(0, os.path.join(ROOT, "webapp", "backend"))
        from glossary_docs import REFERENCE_LAYERS
        wheres = " ".join(l["where"] for l in REFERENCE_LAYERS)
        for target in ("DECISIONS.md", "config.yaml", "ROADMAP.md", "horizons.py"):
            assert target in wheres, f"reference map does not point at {target}"


class TestFactorEvidenceIsSurfaced:
    def test_low_volatility_change_is_documented(self):
        """atr_pct became alpha on 2026-08-30 — both the log and the page must say so."""
        import sys
        sys.path.insert(0, os.path.join(ROOT, "webapp", "backend"))
        from glossary_docs import METRIC_DOCS
        assert "low-volatility" in METRIC_DOCS["atr_pct"]["why"].lower()
        assert "atr_pct" in _decisions()

    def test_measured_findings_appear_on_setup_docs(self):
        import sys
        sys.path.insert(0, os.path.join(ROOT, "webapp", "backend"))
        from glossary_docs import SETUP_DOCS
        for setups in SETUP_DOCS.values():
            for s in setups:
                assert s.get("calibration"), f"{s['name']} has no measured finding shown"


class TestThresholdsAreBoundToConfig:
    """Displayed thresholds must come FROM config.yaml, not be restated beside it.

    The page previously wrote values into the gate prose by hand, so editing
    config.yaml silently made the documentation wrong. These guards make that
    impossible: every configured parameter must have an explanation, and no
    explanation may hard-code a value.
    """

    def _params(self):
        cfg = _config()["leads"]
        found = set(cfg.get("risk", {}))
        for bucket, block in cfg.get("buckets", {}).items():
            if not isinstance(block, dict):
                continue
            for k, v in block.items():
                if isinstance(v, dict):
                    found |= set(v)
                else:
                    found.add(k)
        return found

    def test_every_config_parameter_is_explained(self):
        import sys
        sys.path.insert(0, os.path.join(ROOT, "webapp", "backend"))
        from glossary_docs import PARAM_DOCS
        missing = sorted(self._params() - set(PARAM_DOCS))
        assert missing == [], f"config parameters with no explanation: {missing}"

    def test_parameter_docs_do_not_hard_code_values(self):
        """A doc that states a number will silently disagree the moment config changes.

        Numbers ARE allowed when quoting a measurement ('folds chose 0.60'), which is a
        historical fact rather than a claim about the current setting.
        """
        import sys
        sys.path.insert(0, os.path.join(ROOT, "webapp", "backend"))
        from glossary_docs import PARAM_DOCS
        offenders = []
        for key, (label, why) in PARAM_DOCS.items():
            if re.search(r"\bis (currently )?(set to )?[\d.]+", why.lower()):
                offenders.append(key)
        assert offenders == [], f"docs assert a current value instead of reading it: {offenders}"

    def test_glossary_serves_live_values(self):
        """The endpoint must return the value that is actually in config.yaml."""
        import sys
        sys.path.insert(0, os.path.join(ROOT, "webapp", "backend"))
        sys.path.insert(0, os.path.join(ROOT, "src"))
        os.environ.setdefault("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
        from bucket_leads_service import BucketLeadsService
        g = BucketLeadsService(os.environ["BARSTORE_DATA_DIR"]).glossary()
        b3 = next(b for b in g["buckets"] if b["id"] == 3)
        served = {p["key"]: p["value"] for p in b3["setups"][0]["params"]}
        expected = _config()["leads"]["buckets"][3]["pullback_in_uptrend"]
        assert served == pytest.approx(expected) or served == expected

    def test_risk_settings_are_served(self):
        import sys
        sys.path.insert(0, os.path.join(ROOT, "webapp", "backend"))
        sys.path.insert(0, os.path.join(ROOT, "src"))
        os.environ.setdefault("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
        from bucket_leads_service import BucketLeadsService
        g = BucketLeadsService(os.environ["BARSTORE_DATA_DIR"]).glossary()
        served = {p["key"] for p in g["risk"]}
        assert served == set(_config()["leads"]["risk"])


class TestAcronymGlossary:
    """Every acronym the system uses must be explained, with HOW this platform uses it.

    A textbook definition of ATR does not tell a reader that every threshold here is
    expressed in ATR units, or that levels within one ATR are excluded as noise.
    """

    def _acronyms(self):
        import sys
        sys.path.insert(0, os.path.join(ROOT, "webapp", "backend"))
        from glossary_docs import ACRONYMS
        return ACRONYMS

    def test_every_entry_has_what_and_how(self):
        thin = [a["term"] for a in self._acronyms()
                if not a.get("what") or not a.get("how") or not a.get("expand")]
        assert thin == [], f"incomplete acronym entries: {thin}"

    def test_covers_the_terms_used_in_the_decision_log(self):
        """The log is where a reader meets these terms first."""
        terms = {a["term"] for a in self._acronyms()}
        for needed in ("ATR", "IC", "ICIR", "R:R", "OOS", "expectancy", "walk-forward"):
            assert needed in terms, f"'{needed}' appears in the decision log but is undefined"

    def test_covers_the_metrics_shown_on_setups(self):
        terms = {a["term"] for a in self._acronyms()}
        for needed in ("RSI", "MACD", "ADX", "OBV", "CLV", "ADR"):
            assert needed in terms, f"'{needed}' gates a setup but is undefined"

    def test_records_the_unflattering_usages_too(self):
        """CLV was measured to add nothing and RVOL is unavailable — a glossary that
        omits that is marketing."""
        by_term = {a["term"]: a for a in self._acronyms()}
        assert "no detectable edge" in by_term["CLV"]["how"].lower() or \
               "none" in by_term["CLV"]["how"].lower()
        assert "not yet available" in by_term["RVOL"]["how"].lower()

    def test_rr_explains_that_it_needs_a_hit_rate(self):
        """R:R alone is meaningless — the breakeven relationship is the point."""
        rr = next(a for a in self._acronyms() if a["term"] == "R:R")
        assert "breakeven" in rr["how"].lower() and "hit rate" in rr["how"].lower()

    def test_served_by_the_glossary_endpoint(self):
        import sys
        sys.path.insert(0, os.path.join(ROOT, "webapp", "backend"))
        sys.path.insert(0, os.path.join(ROOT, "src"))
        os.environ.setdefault("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
        from bucket_leads_service import BucketLeadsService
        g = BucketLeadsService(os.environ["BARSTORE_DATA_DIR"]).glossary()
        assert len(g["acronyms"]) >= 25

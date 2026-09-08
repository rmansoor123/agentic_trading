"""Serves the nightly horizon-bucket leads (data/leads_by_bucket.parquet).

Thin read layer: the leads are already constructed, sized and gated by
scripts/precompute_leads.py. Nothing here recomputes or re-ranks — this only reads,
filters and shapes for the API, so what the page shows is exactly what the nightly
produced.
"""
from __future__ import annotations

import math
import os

import pandas as pd

from barstore import horizons as H
from glossary_docs import (METRIC_DOCS, SETUP_DOCS, PIPELINE_DOCS,
                           COMPOSITE_DOC, REFERENCE_LAYERS,
                           REPRODUCE_COMMANDS, PARAM_DOCS,
                           REGIME_DOC, ACRONYMS)


class BucketLeadsService:
    def __init__(self, data_dir: str):
        self.path = os.path.join(data_dir, "leads_by_bucket.parquet")

    def available(self) -> bool:
        return os.path.exists(self.path)

    def _read(self) -> pd.DataFrame:
        if not self.available():
            return pd.DataFrame()
        return pd.read_parquet(self.path)

    @staticmethod
    def _clean(rec: dict) -> dict:
        """NaN/inf are not JSON — send null so the client can render 'not sized'."""
        return {k: (None if isinstance(v, float) and not math.isfinite(v) else v)
                for k, v in rec.items()}

    def buckets(self) -> list[dict]:
        """Every horizon with its lead count, so the UI can show empty buckets too."""
        df = self._read()
        counts = df.groupby("bucket").size().to_dict() if not df.empty else {}
        return [{"id": h.id, "name": h.name, "label": h.label,
                 "style": h.style, "method": h.method, "engine": h.engine,
                 "lead_count": int(counts.get(h.id, 0)), "note": h.note}
                for h in H.HORIZONS]

    def decisions(self) -> dict:
        """The model decision log, served as markdown.

        Read from docs/DECISIONS.md at request time rather than duplicated here, so the
        page and the file cannot disagree — the whole point of the log is that it is the
        one record of why a threshold is what it is.
        """
        path = os.path.join(os.path.dirname(__file__), "..", "..", "docs", "DECISIONS.md")
        path = os.path.abspath(path)
        if not os.path.exists(path):
            return {"markdown": "", "error": "docs/DECISIONS.md not found"}
        with open(path) as fh:
            return {"markdown": fh.read(), "path": "docs/DECISIONS.md"}

    def reference(self) -> dict:
        """Where every kind of information lives — the map, served rather than told."""
        return {"layers": REFERENCE_LAYERS, "commands": REPRODUCE_COMMANDS}

    _CONFIG = os.path.join(os.path.dirname(__file__), "..", "..", "config.yaml")

    def _live_config(self) -> dict:
        """The leads block of config.yaml, read fresh on every request.

        Thresholds are READ, never restated in the docs. An earlier version wrote them
        into the gate prose by hand, so editing config.yaml silently made the page wrong.
        """
        import yaml
        try:
            with open(os.path.abspath(self._CONFIG)) as fh:
                return yaml.safe_load(fh).get("leads", {}) or {}
        except Exception:                                # noqa: BLE001
            return {}

    @staticmethod
    def _params(values: dict) -> list[dict]:
        """Config values joined to their explanations, in a stable order."""
        out = []
        for key, value in sorted(values.items()):
            label, why = PARAM_DOCS.get(key, (key.replace("_", " "), ""))
            out.append({"key": key, "value": value, "label": label, "why": why})
        return out

    def glossary(self) -> dict:
        """Everything that goes into a lead, sourced from the registry itself.

        Read from barstore.horizons and the model specs rather than restated here, so
        the page cannot drift from what the nightly actually runs.
        """
        from barstore.scoring.horizon_models import MODEL_SPECS, DEFAULT_WEIGHTS
        cfg = self._live_config()
        buckets = []
        for h in H.HORIZONS:
            entry = {
                "id": h.id, "name": h.name, "label": h.label, "style": h.style,
                "engine": h.engine, "method": h.method, "note": h.note,
                "min_days": h.min_days, "max_days": h.max_days,
                "stop_atr": list(h.stop_atr),
                "metrics": list(h.required_metrics()),
                "setups": SETUP_DOCS.get(h.id, []),
                "model": None,
                "params": [],
            }
            bucket_cfg = cfg.get("buckets", {}).get(h.id, {}) or {}
            # composite buckets hold flat params; setup buckets nest them per setup
            flat = {k: v for k, v in bucket_cfg.items() if not isinstance(v, dict)}
            if flat:
                entry["params"] = self._params(flat)
            entry["setups"] = [
                {**s_doc, "params": self._params(bucket_cfg.get(s_doc["name"], {}) or {})}
                for s_doc in SETUP_DOCS.get(h.id, [])
            ]
            if h.id in MODEL_SPECS:
                cats: dict[str, list] = {}
                for name, cat, orient in MODEL_SPECS[h.id]:
                    cats.setdefault(cat, []).append(
                        {"metric": name, "orientation": orient})
                entry["model"] = {
                    "categories": [{"name": c, "weight": DEFAULT_WEIGHTS[h.id].get(c, 0),
                                    "factors": f} for c, f in cats.items()],
                }
            buckets.append(entry)
        return {"buckets": buckets, "metrics": METRIC_DOCS,
                "pipeline": PIPELINE_DOCS, "composite": COMPOSITE_DOC, "regime": REGIME_DOC,
                "acronyms": ACRONYMS,
                "grid": list(H.MEASUREMENT_GRID),
                "risk": self._params(cfg.get("risk", {}) or {}),
                "top_n": cfg.get("top_n")}

    def leads(self, bucket: int | None = None, sectors: list[str] | None = None,
              min_rr: float = 0.0, top_n: int = 50) -> dict:
        df = self._read()
        if df.empty:
            return {"as_of": None, "total": 0, "leads": [], "buckets": self.buckets()}
        if bucket is not None:
            df = df[df["bucket"] == bucket]
        if sectors:
            df = df[df["sector"].isin(sectors)]
        if min_rr:
            df = df[df["rr"].fillna(0) >= min_rr]
        total = len(df)
        df = df.sort_values("strength", ascending=False).head(top_n)
        return {"as_of": str(self._read()["as_of"].iloc[0]),
                "total": int(total),
                "leads": [self._clean(r) for r in df.to_dict("records")],
                "buckets": self.buckets()}

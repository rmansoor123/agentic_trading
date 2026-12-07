# webapp/backend/lab_leads_service.py
"""Serves the nightly lab leads by bucket and side, for one universe — "all"
(data/lab_leads.parquet, from data/lab/) or "large" (data/lab_leads_large.parquet, from
data/lab_large/); see barstore.lab.universes.

Thin read layer, like BucketLeadsService: the leads are built by
scripts/precompute_lab_leads.py from the signals the lab validated. A bucket/side with
no live signal says so — the page must never imply a horizon has an edge it does not.
"""
from __future__ import annotations

import json
import math
import os

import pandas as pd

from barstore import horizons as H
from barstore.lab.live import lab_version, latest_run_date, live_signals
from barstore.lab.registry import BUCKET_HORIZONS
from barstore.lab.universes import universe

NO_SIGNAL = "No validated signal yet"


class LabLeadsService:
    def __init__(self, data_dir: str, universe_name: str = "all"):
        self.universe = universe(universe_name)
        stem = self.universe.leads_stem
        self.leads_path = os.path.join(data_dir, f"{stem}.parquet")
        self.lab_dir = os.path.join(data_dir, self.universe.lab_subdir)
        self.results_path = os.path.join(self.lab_dir, "results.parquet")
        self.meta_path = os.path.join(data_dir, f"{stem}_meta.json")

    def _leads(self) -> pd.DataFrame:
        return pd.read_parquet(self.leads_path) if os.path.exists(self.leads_path) \
            else pd.DataFrame()

    def _meta(self) -> dict | None:
        """The sidecar written with the leads: the live set they were built from."""
        if not os.path.exists(self.meta_path):
            return None
        with open(self.meta_path) as f:
            return json.load(f)

    def _live(self) -> dict[tuple[int, str], list[dict]]:
        """Live signals per (bucket, side) as {name, family, t} — from the sidecar, so the
        page names the set the leads were built from; results.parquet only as fallback."""
        meta = self._meta()
        if meta is not None:
            out = {}
            for key, sigs in (meta.get("live") or {}).items():
                b, s = key.split(":")
                out[(int(b), s)] = sigs
            return out
        if not os.path.exists(self.results_path):
            return {}
        return {k: [{"name": s.name, "family": s.family, "t": s.t} for s in v]
                for k, v in live_signals(pd.read_parquet(self.results_path)).items()}

    def results_changed(self) -> bool:
        """True when the lab has re-run (different passed set or run date) since the
        current leads were built."""
        meta = self._meta()
        if meta is None or not os.path.exists(self.results_path):
            return False
        current = lab_version(pd.read_parquet(self.results_path),
                              latest_run_date(self.lab_dir))
        return meta.get("lab_version") != current

    @staticmethod
    def _clean(rec: dict) -> dict:
        out = {k: (None if isinstance(v, float) and not math.isfinite(v) else v)
               for k, v in rec.items()}
        for k in ("signals", "disagree"):
            out[k] = json.loads(out[k]) if out.get(k) else []
        return out

    def buckets(self, side: str) -> list[dict]:
        df = self._leads()
        live = self._live()
        counts = (df[df["side"] == side].groupby("bucket").size().to_dict()
                  if not df.empty else {})
        out = []
        for h in H.HORIZONS:
            sigs = live.get((h.id, side), [])
            note = h.note
            if h.id in BUCKET_HORIZONS and not sigs:
                note = NO_SIGNAL
            out.append({"id": h.id, "name": h.name, "label": h.label, "style": h.style,
                        "lead_count": int(counts.get(h.id, 0)),
                        "live_signals": [{"name": s["name"], "family": s["family"],
                                          "t": round(float(s["t"]), 2)} for s in sigs],
                        "note": note})
        return out

    def leads(self, bucket: int | None, side: str, top_n: int = 50) -> dict:
        df = self._leads()
        empty = {"as_of": None, "side": side, "universe": self.universe.name,
                 "total": 0, "leads": [],
                 "buckets": self.buckets(side), "lab_version": None,
                 "results_changed": self.results_changed()}
        if df.empty:
            return empty
        sel = df[df["side"] == side]
        if bucket is not None:
            sel = sel[sel["bucket"] == bucket]
        total = len(sel)
        sel = sel.sort_values("strength", ascending=False).head(top_n)
        return {"as_of": str(df["as_of"].iloc[0]), "side": side,
                "universe": self.universe.name, "total": int(total),
                "leads": [self._clean(r) for r in sel.to_dict("records")],
                "buckets": self.buckets(side),
                "lab_version": str(df["lab_version"].iloc[0]),
                "results_changed": self.results_changed()}

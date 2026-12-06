# webapp/backend/lab_leads_service.py
"""Serves the nightly lab leads (data/lab_leads.parquet) by bucket and side.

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
from barstore.lab.live import live_signals
from barstore.lab.registry import BUCKET_HORIZONS

NO_SIGNAL = "No validated signal yet"


class LabLeadsService:
    def __init__(self, data_dir: str):
        self.leads_path = os.path.join(data_dir, "lab_leads.parquet")
        self.results_path = os.path.join(data_dir, "lab", "results.parquet")

    def _leads(self) -> pd.DataFrame:
        return pd.read_parquet(self.leads_path) if os.path.exists(self.leads_path) \
            else pd.DataFrame()

    def _live(self) -> dict:
        if not os.path.exists(self.results_path):
            return {}
        return live_signals(pd.read_parquet(self.results_path))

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
                        "live_signals": [{"name": s.name, "family": s.family,
                                          "t": round(s.t, 2)} for s in sigs],
                        "note": note})
        return out

    def leads(self, bucket: int | None, side: str, top_n: int = 50) -> dict:
        df = self._leads()
        empty = {"as_of": None, "side": side, "total": 0, "leads": [],
                 "buckets": self.buckets(side), "lab_version": None}
        if df.empty:
            return empty
        sel = df[df["side"] == side]
        if bucket is not None:
            sel = sel[sel["bucket"] == bucket]
        total = len(sel)
        sel = sel.sort_values("strength", ascending=False).head(top_n)
        return {"as_of": str(df["as_of"].iloc[0]), "side": side, "total": int(total),
                "leads": [self._clean(r) for r in sel.to_dict("records")],
                "buckets": self.buckets(side),
                "lab_version": str(df["lab_version"].iloc[0])}

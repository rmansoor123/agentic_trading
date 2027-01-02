# webapp/backend/playbook_service.py
"""Serves the daily playbook (data/playbook.parquet): every lead, long and short, from every
source, with its conviction — and the conviction track record from the ledger.

Thin read layer. The playbook is built by scripts/precompute_conviction.py. Universe "all"
is the legacy setups plus the all-stock lab leads; "large" is the large-cap lab leads plus
the legacy setups on stocks worth $2B+.
"""
from __future__ import annotations

import json
import math
import os

import pandas as pd

from barstore import horizons as H
from barstore.conviction import SCORE_VERSION
from barstore.ledger import by_conviction

KIND_LABEL = {"tested": "Signal tested", "setup": "Setup", "screen": "Screen"}
# Untested longs held 1-12 months: no long signal passes the lab at these holds and the model
# behind them trails SPY live (docs/DECISIONS.md, 2026-12-24). A lab-tested lead is never marked.
UNPROVEN_FROM_BUCKET = 5


def is_unproven(kind: str, bucket: int, side: str) -> bool:
    return kind != "tested" and side == "long" and int(bucket) >= UNPROVEN_FROM_BUCKET


class PlaybookService:
    def __init__(self, data_dir: str):
        self.path = os.path.join(data_dir, "playbook.parquet")
        self.outcomes_path = os.path.join(data_dir, "lead_outcomes.parquet")

    def _book(self, universe: str) -> pd.DataFrame:
        if not os.path.exists(self.path):
            return pd.DataFrame()
        b = pd.read_parquet(self.path)
        if b.empty:
            return b
        if universe == "large":
            keep = (b["source"] == "lab_large") | ((b["source"] != "lab")
                                                   & b["large_cap"].fillna(False).astype(bool))
        else:
            keep = b["source"] != "lab_large"
        return b[keep]

    @staticmethod
    def _clean(rec: dict) -> dict:
        out = {k: (None if isinstance(v, float) and not math.isfinite(v) else v)
               for k, v in rec.items()}
        for k, empty in (("signals", []), ("disagree", []), ("conviction_parts", {})):
            raw = out.get(k)
            try:
                out[k] = json.loads(raw) if raw else empty
            except (TypeError, ValueError):
                out[k] = empty
        out["unproven"] = is_unproven(out.get("kind"), out["bucket"], out["side"])
        out["kind_label"] = "Unproven" if out["unproven"] else KIND_LABEL.get(out.get("kind"), out.get("kind"))
        return out

    def buckets(self, side: str, universe: str = "all") -> list[dict]:
        b = self._book(universe)
        sel = b[b["side"] == side] if not b.empty else b
        out = []
        for h in H.HORIZONS:
            g = sel[sel["bucket"] == h.id] if not sel.empty else sel
            out.append({"id": h.id, "name": h.name, "label": h.label, "style": h.style,
                        "lead_count": int(len(g)),
                        "kinds": {k: int(v) for k, v in g["kind"].value_counts().items()}
                        if len(g) else {},
                        "unproven": bool(len(g)) and all(is_unproven(k, h.id, side) for k in g["kind"]),
                        "high": int((g["tier"] == "High").sum()) if len(g) else 0})
        return out

    def leads(self, side: str, bucket: int | None = None, universe: str = "all",
              top_n: int = 50) -> dict:
        b = self._book(universe)
        if b.empty:
            return {"as_of": None, "side": side, "universe": universe, "total": 0,
                    "leads": [], "buckets": self.buckets(side, universe)}
        sel = b[b["side"] == side]
        if bucket is not None:
            sel = sel[sel["bucket"] == bucket]
        total = len(sel)
        sel = sel.sort_values(["conviction", "strength"], ascending=False, kind="mergesort")
        return {"as_of": str(b["as_of"].astype(str).max()), "side": side,
                "universe": universe, "total": int(total),
                "leads": [self._clean(r) for r in sel.head(top_n).to_dict("records")],
                "buckets": self.buckets(side, universe)}

    def track(self, since: str | None = None) -> dict:
        """Results by conviction tier and side, from scored leads only. `rows` are leads scored by
        the current score; `earlier` holds the same table for leads scored before it changed."""
        if not os.path.exists(self.outcomes_path):
            return {"rows": [], "since": since, "scored": 0}
        o = pd.read_parquet(self.outcomes_path)
        if "tier" not in o.columns:
            return {"rows": [], "since": since, "scored": 0}
        o = o[o["tier"] != "Unscored"]
        if since:
            o = o[o["as_of"].astype(str) >= since]
        version = o["score_version"].fillna(1) if "score_version" in o.columns else pd.Series(1, index=o.index)
        out = {**self._track_table(o[version >= SCORE_VERSION]), "since": since}
        old = o[version < SCORE_VERSION]
        if len(old):
            out["earlier"] = self._track_table(old)
        return out

    @staticmethod
    def _track_table(o: pd.DataFrame) -> dict:
        t = by_conviction(o, by=["tier", "direction"])
        rows = [{k: (None if isinstance(v, float) and not math.isfinite(v) else v)
                 for k, v in r.items()} for r in t.to_dict("records")]
        return {"rows": rows, "scored": int(len(o)),
                "first": str(o["as_of"].min()) if len(o) else None,
                "last": str(o["as_of"].max()) if len(o) else None}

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

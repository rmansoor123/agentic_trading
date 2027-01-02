# webapp/backend/book_service.py
"""Serves the Daily Book on probation (data/book/): today's positions for one universe x
variant, its live record, and the replay's test-period numbers beside it.

Thin read layer. Built nightly by scripts/precompute_book.py.
"""
from __future__ import annotations

import json
import math
import os

import pandas as pd

from barstore.book import live as L


def _clean(v):
    return None if isinstance(v, float) and not math.isfinite(v) else v


class BookService:
    def __init__(self, data_dir: str):
        self.dir = os.path.join(data_dir, "book")

    def _read(self, name: str) -> pd.DataFrame:
        p = os.path.join(self.dir, name)
        return pd.read_parquet(p) if os.path.exists(p) else pd.DataFrame()

    def _meta(self) -> dict:
        p = os.path.join(self.dir, "live_meta.json")
        if not os.path.exists(p):
            return {}
        with open(p) as f:
            return json.load(f)

    def book(self, universe: str = "all", variant: str = "sector_neutral") -> dict:
        meta = self._meta()
        j = self._read("journal.parquet")
        t = self._read("track.parquet")
        key = f"{universe}:{variant}"
        out = {"as_of": meta.get("as_of"), "status": meta.get("status", L.STATUS),
               "universe": universe, "variant": variant, "replay": meta.get("replay"),
               "signals": meta.get("signals", {}).get(universe, []),
               "replay_test": meta.get("replay_test", {}).get(key),
               "review_after": L.REVIEW_AFTER,
               "long": [], "short": [], "hedge": None, "live": L.summary(pd.DataFrame()),
               "daily": []}
        if not j.empty:
            last = str(j["as_of"].max())
            day = j[(j["as_of"].astype(str) == last) & (j["universe"] == universe)
                    & (j["variant"] == variant)]
            for side in ("long", "short"):
                s = day[day["side"] == side].sort_values("score", ascending=(side == "short"))
                out[side] = [{k: _clean(v) for k, v in r.items()} for r in
                             s[["ticker", "sector", "weight", "beta", "score"]].to_dict("records")]
            h = day[day["side"] == "hedge"]
            out["hedge"] = float(h["weight"].iloc[0]) if len(h) else None
            out["as_of"] = last
        if not t.empty:
            mine = t[(t["universe"] == universe) & (t["variant"] == variant)].sort_values("as_of")
            when = self._read("recorded.parquet")
            sure = L.in_time(mine, when)
            out["live"] = L.summary(mine[sure]) | {"not_counted": int((~sure).sum()), "all_days": L.summary(mine)["cumulative"]}
            cum = (1 + mine["total"].astype("float64")).cumprod() - 1
            spy = (1 + mine["spy"].astype("float64")).cumprod() - 1
            out["daily"] = [{"date": str(d), "total": _clean(float(x)), "cum": _clean(float(c)),
                             "spy_cum": _clean(float(s)), "in_time": bool(k)}
                            for d, x, c, s, k in zip(mine["as_of"], mine["total"], cum, spy, sure)]
        return out

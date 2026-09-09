"""Named, repeatable reports — assembled on request from artifacts the nightly writes.

A report differs from the research page in what it takes as its subject. Research
answers "tell me about THIS ticker". A report answers "tell me about the lead set as a
whole, and where any given name sits inside it".

The first one is the LEAD COHORT REPORT. It segments the day's leads by market-cap
band and puts signal quality, trade geometry and fundamentals side by side, because the
question that motivated it — "how does the strongest lead compare to GOOG and AMZN" —
could not be answered from a per-ticker page: it needs the cohort.

Two readings it is deliberately built to make obvious:

* STRENGTH IS NOT COMPARABLE ACROSS SETUPS. Each setup scores fit to its OWN pattern,
  and they gate on different things — strong_close_continuation does not look at ADX at
  all, so a 0.97 there and a 0.93 on momentum_continuation are not the same claim.
  Peers are therefore grouped BY SETUP, never ranked globally.
* SIGNAL AND GEOMETRY DIVERGE. The strongest signals here carry the worst reward ratios,
  because a hard-trending name has no nearby structure to stop against and falls back to
  the horizon's ATR cap. Both are shown on every row so the trade is never judged by the
  signal alone.
"""
from __future__ import annotations

import os

import pandas as pd

from service import BadRequest

CAP_BINS = [0, 1e9, 10e9, 50e9, 100e9, 1e15]
CAP_LABELS = ["< $1B", "$1-10B", "$10-50B", "$50-100B", "> $100B"]

# Columns pulled from the metrics table to characterise each lead. Kept small on
# purpose: a report that prints all 74 metrics is a data dump, not a report.
_SIGNAL_COLS = ["adx", "rs_spy", "mom_63", "atr_pct", "pct_52w", "trend_template",
                "obv_slope", "up_down_vol", "mfi", "profit_margin", "roe", "beta"]

SETUP_BUCKETS = (2, 3, 4)          # pattern setups — the composite buckets rank instead


class ReportsService:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir

    def _read(self, name: str) -> pd.DataFrame:
        p = os.path.join(self.data_dir, f"{name}.parquet")
        if not os.path.exists(p):
            raise BadRequest(f"{name}.parquet not found — run the nightly first")
        return pd.read_parquet(p)

    def cohort(self, setup: str | None = None, bucket: int | None = None,
               reference: list[str] | None = None,
               setups_only: bool = True) -> dict:
        """The Lead Cohort Report.

        `setup` / `bucket` narrow the cohort. `reference` adds tickers that are NOT
        leads for side-by-side comparison — the reason the report exists.
        """
        leads = self._read("leads_by_bucket")
        metrics = self._read("metrics")
        if leads.empty:
            raise BadRequest("no leads for the current as_of")

        cols = ["ticker"] + [c for c in _SIGNAL_COLS if c in metrics.columns]
        j = leads.merge(metrics[cols], on="ticker", how="left", suffixes=("", "_m"))
        if setups_only:
            j = j[j["bucket"].isin(SETUP_BUCKETS)]
        if setup:
            j = j[j["setup"] == setup]
        if bucket is not None:
            j = j[j["bucket"] == int(bucket)]
        if j.empty:
            raise BadRequest("no leads match that filter")

        j["cap_band"] = pd.cut(j["market_cap"], bins=CAP_BINS, labels=CAP_LABELS)

        # ---- distribution across cap bands, per bucket ----
        allleads = self._read("leads_by_bucket")
        allleads["cap_band"] = pd.cut(allleads["market_cap"], bins=CAP_BINS, labels=CAP_LABELS)
        dist = (pd.crosstab(allleads["cap_band"], allleads["bucket"], dropna=False)
                  .reindex(CAP_LABELS, fill_value=0))
        distribution = [{"band": b, "by_bucket": {str(k): int(v) for k, v in row.items()},
                         "total": int(row.sum())}
                        for b, row in dist.iterrows()]

        # ---- the cohort itself, grouped by cap band ----
        bands = []
        for band in CAP_LABELS:
            rows = j[j["cap_band"] == band].sort_values("strength", ascending=False)
            if rows.empty:
                continue
            bands.append({"band": band, "count": int(len(rows)),
                          "leads": [self._row(r) for _, r in rows.iterrows()]})

        # ---- peer groups, BY SETUP — strength does not compare across them ----
        peers = []
        for name, g in j.groupby("setup"):
            g = g.sort_values("strength", ascending=False)
            caps = g["market_cap"].dropna()
            peers.append({
                "setup": name, "count": int(len(g)),
                "cap_min": float(caps.min()) if len(caps) else None,
                "cap_max": float(caps.max()) if len(caps) else None,
                "cap_median": float(caps.median()) if len(caps) else None,
                "median_rr": float(g["rr"].median()),
                "at_atr_cap": int((g["rr"].round(2) == 1.50).sum()),
                "leads": [self._row(r) for _, r in g.iterrows()],
            })
        peers.sort(key=lambda p: -p["count"])

        return {
            "report": "lead_cohort",
            "title": "Lead Cohort Report",
            "as_of": str(leads["as_of"].iloc[0]),
            "regime": (str(leads["regime"].iloc[0])
                       if "regime" in leads.columns and pd.notna(leads["regime"].iloc[0])
                       else None),
            "filters": {"setup": setup, "bucket": bucket, "setups_only": setups_only},
            "total_leads": int(len(allleads)),
            "cohort_size": int(len(j)),
            "distribution": distribution,
            "bands": bands,
            "peers": peers,
            "reference": self._reference(reference, metrics),
            "notes": [
                "Strength ranks fit WITHIN one setup and is not comparable across "
                "setups — strong_close_continuation does not gate on ADX at all.",
                "R:R of exactly 1.50 means the stop hit the horizon's ATR cap because "
                "no tighter structural level was found, not that a level was chosen.",
                "Reference tickers are shown for comparison only. Asking about a "
                "ticker never makes it a lead.",
            ],
        }

    @staticmethod
    def _row(r: pd.Series) -> dict:
        def num(k):
            v = r.get(k)
            return None if v is None or pd.isna(v) else float(v)
        return {
            "ticker": str(r["ticker"]), "bucket": int(r["bucket"]),
            "setup": str(r["setup"]), "sector": str(r.get("sector") or ""),
            "market_cap": num("market_cap"), "strength": num("strength"),
            "rr": num("rr"), "entry": num("entry"), "stop": num("stop"),
            "target": num("target"), "risk_atr": num("risk_atr"),
            **{k: num(k) for k in _SIGNAL_COLS},
        }

    def _reference(self, tickers: list[str] | None, metrics: pd.DataFrame) -> list[dict]:
        """Non-lead comparison names — the whole point of the report."""
        if not tickers:
            return []
        out = []
        leads = set(self._read("leads_by_bucket")["ticker"])
        for t in tickers:
            row = metrics[metrics["ticker"] == t.upper()]
            if row.empty:
                out.append({"ticker": t.upper(), "in_universe": False})
                continue
            r = row.iloc[0]
            def num(k):
                v = r.get(k)
                return None if v is None or pd.isna(v) else float(v)
            out.append({
                "ticker": t.upper(), "in_universe": True,
                "is_lead": t.upper() in leads,
                "sector": str(r.get("sector") or ""),
                "market_cap": num("market_cap"),
                "cap_band": _band(num("market_cap")),
                **{k: num(k) for k in _SIGNAL_COLS},
            })
        return out


def _band(cap: float | None) -> str | None:
    if cap is None:
        return None
    for hi, lab in zip(CAP_BINS[1:], CAP_LABELS):
        if cap < hi:
            return lab
    return CAP_LABELS[-1]

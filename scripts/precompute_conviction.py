# scripts/precompute_conviction.py
"""Score every lead with a conviction (barstore.conviction) and build the daily playbook.

Runs after the lead builders and before the ledger (scripts/pipeline.sh). Reads the legacy
setup leads (data/leads_by_bucket.parquet) and the lab leads (data/lab_leads.parquet,
data/lab_leads_large.parquet), scores them together — so a ticker on a list the other way
is seen — writes `conviction`, `tier` and `conviction_parts` back into each file (the
ledger journals them from there), and writes data/playbook.parquet: every lead, long and
short, in one table for the Horizons page. No API calls.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_conviction.py
"""
from __future__ import annotations

import os
import sys
import time
from datetime import date, timedelta

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore import conviction as cv                                # noqa: E402
from barstore.store.barstore import BarStore                         # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# lead file -> the source its rows carry when the file has no `source` column
LEAD_FILES = {"leads_by_bucket.parquet": "legacy", "lab_leads.parquet": "lab",
              "lab_leads_large.parquet": "lab_large"}
LARGE_CAP = 2e9
PLAYBOOK_COLUMNS = [
    "as_of", "ticker", "sector", "market_cap", "large_cap", "bucket", "bucket_name",
    "horizon_label", "side", "source", "kind", "setup", "strength", "entry", "stop", "target",
    "rr", "risk_atr", "reward_atr", "atr_pct", "dollar_volume", "hold_bars", "rationale",
    "signals", "disagree", "conviction", "tier", "conviction_parts", "record_n",
    "record_mean", "record_days",
]


def _normalize(df: pd.DataFrame, source: str) -> pd.DataFrame:
    d = df.copy()
    if "source" not in d.columns:
        d["source"] = source
    d["source"] = d["source"].fillna(source)
    if "side" not in d.columns:
        d["side"] = d["direction"]
    d["side"] = d["side"].astype(str).str.lower().replace({"buy": "long", "sell": "short"})
    for col, default in (("signals", ""), ("disagree", "[]"), ("hold_bars", np.nan)):
        if col not in d.columns:
            d[col] = default
    d["signals"] = d["signals"].fillna("")
    return d


def context(data_dir: str, as_of: str, store=None) -> cv.Context:
    """Everything the score reads besides the leads, as known on `as_of`."""
    out_path = os.path.join(data_dir, "lead_outcomes.parquet")
    outcomes = pd.read_parquet(out_path) if os.path.exists(out_path) else pd.DataFrame()
    insider_buyers: set = set()
    ins_path = os.path.join(data_dir, "insider.parquet")
    if os.path.exists(ins_path):
        ins = pd.read_parquet(ins_path, columns=["ticker", "filing_date", "code"])
        since = (date.fromisoformat(as_of) - timedelta(days=30)).isoformat()
        ins = ins[(ins["code"] == "P") & (ins["filing_date"] > since)
                  & (ins["filing_date"] <= as_of)]
        insider_buyers = set(ins["ticker"])
    last: dict = {}
    nxt: dict = {}
    e_path = os.path.join(data_dir, "earnings.parquet")
    if os.path.exists(e_path):
        e = pd.read_parquet(e_path, columns=["ticker", "report_date", "actual", "estimate"])
        done = e[(e["report_date"] <= as_of) & e["actual"].notna() & e["estimate"].notna()]
        done = done.sort_values("report_date").groupby("ticker").tail(1)
        last = {t: (d, float(a - est)) for t, d, a, est in
                zip(done["ticker"], done["report_date"], done["actual"], done["estimate"])}
        ahead = e[e["report_date"] > as_of].sort_values("report_date").groupby("ticker").head(1)
        nxt = dict(zip(ahead["ticker"], ahead["report_date"]))
    # scheduled reports (scripts/update_events.py update_upcoming, replaced nightly)
    u_path = os.path.join(data_dir, "earnings_upcoming.parquet")
    if os.path.exists(u_path):
        u = pd.read_parquet(u_path, columns=["ticker", "report_date"])
        u = u[u["report_date"] > as_of]
        for t, d in zip(u["ticker"], u["report_date"]):
            if t not in nxt or d < nxt[t]:
                nxt[t] = d
    regime = None
    try:
        store = store or BarStore(data_dir)
        spy = store.benchmark("0000-01-01", as_of, as_of=as_of)["close"]
        if len(spy) >= 50:
            regime = "up" if spy.iloc[-1] > spy.tail(50).mean() else "down"
    except Exception:                                    # noqa: BLE001 — unknown regime
        regime = None
    return cv.Context(as_of=as_of, record=cv.setup_record(outcomes, as_of),
                      insider_buyers=insider_buyers, earnings_last=last,
                      earnings_next=nxt, regime=regime)


def _write(df: pd.DataFrame, path: str) -> None:
    df.to_parquet(path + ".tmp", index=False)
    os.replace(path + ".tmp", path)


def run(data_dir: str, progress=print, store=None) -> pd.DataFrame:
    t0 = time.time()
    frames = {}
    for name, source in LEAD_FILES.items():
        path = os.path.join(data_dir, name)
        if os.path.exists(path):
            df = pd.read_parquet(path)
            if not df.empty:
                frames[name] = _normalize(df, source)
    if not frames:
        progress("no leads to score")
        empty = pd.DataFrame(columns=PLAYBOOK_COLUMNS)
        _write(empty, os.path.join(data_dir, "playbook.parquet"))
        return empty
    allleads = pd.concat([f.assign(_file=n) for n, f in frames.items()], ignore_index=True)
    as_of = str(allleads["as_of"].astype(str).max())
    current = allleads["as_of"].astype(str) == as_of
    stale = sorted(set(allleads.loc[~current, "_file"]))
    if stale:
        # a builder that failed tonight leaves yesterday's file: neither score it with
        # today's context nor let it count for or against today's leads
        progress(f"skipping lead files not from {as_of}: {stale}")
    allleads = allleads[current].reset_index(drop=True)
    ctx = context(data_dir, as_of, store=store)
    scored = cv.score(allleads, ctx)
    for name in frames:
        if name in stale:
            continue
        part = scored[scored["_file"] == name]
        orig = pd.read_parquet(os.path.join(data_dir, name))
        for col in ("conviction", "tier", "conviction_parts"):
            orig[col] = part[col].to_numpy()
        _write(orig, os.path.join(data_dir, name))
    rec = [ctx.record.get((s, int(b), st, sd)) for s, b, st, sd in
           zip(scored["source"], scored["bucket"], scored["setup"], scored["side"])]
    scored["record_n"] = [r[0] if r else 0 for r in rec]
    scored["record_mean"] = [r[1] if r else np.nan for r in rec]
    scored["record_days"] = [r[2] if r and r[2] else np.nan for r in rec]
    scored["kind"] = scored["source"].map(cv.kind_of)
    scored["large_cap"] = (scored["market_cap"].astype("float64") >= LARGE_CAP) | \
        (scored["source"] == "lab_large")
    for col in PLAYBOOK_COLUMNS:
        if col not in scored.columns:
            scored[col] = np.nan
    book = scored[PLAYBOOK_COLUMNS].sort_values("conviction", ascending=False,
                                                kind="mergesort").reset_index(drop=True)
    _write(book, os.path.join(data_dir, "playbook.parquet"))
    tiers = book.groupby(["side", "tier"]).size().to_dict()
    progress(f"playbook {as_of}: {len(book)} leads, regime {ctx.regime}, tiers {tiers} "
             f"in {time.time() - t0:.0f}s")
    return book


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    run(data_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())

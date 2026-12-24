# scripts/check_health.py
"""Nightly data health check (src/barstore/health.py), run by scripts/pipeline.sh after the
metrics and before the leads.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/check_health.py           # check
    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/check_health.py --accept  # today's shifts are real

Profiles data/metrics.parquet and the liquid names' market caps, appends the profile to
data/health/profiles.parquet and writes data/health/latest.json (shown in the app).
Exit 2 on a critical finding: the pipeline keeps yesterday's leads and the 6 AM run
retries. `--accept` marks today's profile as the new normal and exits 0.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pandas as pd                                               # noqa: E402

from barstore import health as H                                 # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEXT_COLUMNS = {"ticker", "sector", "as_of"}
LIQUID_DOLLAR_VOLUME = 20e6


def liquid_market_cap_zero(data_dir: str) -> float | None:
    """Share of common stocks that traded >= $20M last session with market_cap 0 or missing
    (the 2026-09 defect dropped Oracle, JPMorgan and ~900 others this way)."""
    try:
        bench = pd.read_parquet(os.path.join(data_dir, "benchmark.parquet"), columns=["date"])
        last = str(bench["date"].astype(str).max())
        bars = pd.read_parquet(os.path.join(data_dir, "bars.parquet"),
                               columns=["ticker", "close", "volume"], filters=[("date", "==", last)])
        secs = pd.read_parquet(os.path.join(data_dir, "securities.parquet"),
                               columns=["ticker", "type", "market_cap"])
    except Exception:                                    # noqa: BLE001 — rule skipped
        return None
    liquid = set(bars.loc[bars["close"] * bars["volume"] >= LIQUID_DOLLAR_VOLUME, "ticker"])
    s = secs[(secs["type"] == "common") & secs["ticker"].isin(liquid)]
    return float((s["market_cap"].fillna(0) <= 0).mean()) if len(s) else None


def run(data_dir: str, accept: bool = False, log=print) -> int:
    metrics = pd.read_parquet(os.path.join(data_dir, "metrics.parquet"))
    as_of = str(metrics["as_of"].max())
    today = H.profile(metrics, "metrics", as_of)
    hdir = os.path.join(data_dir, "health")
    os.makedirs(hdir, exist_ok=True)
    ppath = os.path.join(hdir, "profiles.parquet")
    history = pd.read_parquet(ppath) if os.path.exists(ppath) else pd.DataFrame(columns=H.PROFILE_COLUMNS)
    numeric = {"metrics": {c for c in metrics.columns if c not in TEXT_COLUMNS}}
    mcz = liquid_market_cap_zero(data_dir)
    findings = H.absolute_rules(today, numeric, mcz) + H.compare(today, history)
    if accept:
        today["accepted"] = True
    keep = history[history["as_of"] != as_of] if not history.empty else history
    allp = pd.concat([keep, today], ignore_index=True) if not keep.empty else today
    allp.to_parquet(ppath + ".tmp", index=False)
    os.replace(ppath + ".tmp", ppath)
    st = "ok" if accept else H.status(findings)
    out = {"as_of": as_of, "checked_at": dt.datetime.now().isoformat(timespec="minutes"),
           "status": st, "accepted": accept, "liquid_market_cap_zero": mcz,
           "history_days": int(history["as_of"].nunique()) if not history.empty else 0,
           "findings": findings}
    with open(os.path.join(hdir, "latest.json.tmp"), "w") as f:
        json.dump(out, f, default=str, indent=1)
    os.replace(os.path.join(hdir, "latest.json.tmp"), os.path.join(hdir, "latest.json"))
    log(f"data health {as_of}: {st} ({len(findings)} finding(s), {out['history_days']} days of history)"
        + (" — accepted as the new normal" if accept else ""))
    for f in findings:
        log(f"  {f['severity'].upper()} {f['table']}.{f['column']}: {f['rule']} — {f['detail']}")
    return 2 if st == "critical" else 0


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    return run(data_dir, accept="--accept" in sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())

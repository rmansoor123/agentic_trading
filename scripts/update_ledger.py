"""Journal today's leads and stamp outcomes on everything journaled before.

Runs nightly after precompute_leads. Free — no API calls.

The journal is APPEND-ONLY. A lead is recorded the day it is published, before its
outcome exists, which is what makes this evidence rather than a backtest. Outcomes are
recomputed each night for rows that have gained enough history; still-running trades
stay marked open rather than being counted as zero.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/update_ledger.py
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pandas as pd                                          # noqa: E402

from barstore.ledger import (journal_leads, evaluate, summarize,   # noqa: E402
                             decay_by_horizon, JOURNAL_COLUMNS)
from barstore.store.barstore import BarStore                 # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_FAR = "9999-12-31"


def _code_version() -> str:
    """Short git SHA, so a change in results can be traced to a change in code."""
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                              capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:                                        # noqa: BLE001
        return ""


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    store = BarStore(data_dir)
    t0 = time.time()

    leads_path = os.path.join(data_dir, "leads_by_bucket.parquet")
    if not os.path.exists(leads_path):
        print("no leads to journal — run scripts/precompute_leads.py first")
        return 1
    leads = pd.read_parquet(leads_path)

    journal_path = os.path.join(data_dir, "lead_journal.parquet")
    existing = (pd.read_parquet(journal_path) if os.path.exists(journal_path)
                else pd.DataFrame(columns=JOURNAL_COLUMNS))

    today = pd.Timestamp.now().strftime("%Y-%m-%d")
    fresh = journal_leads(leads, journaled_at=today, code_version=_code_version())

    # Idempotent: re-running on the same as_of must not duplicate rows, since the
    # nightly may run more than once and a duplicated lead would double-count in every
    # aggregate afterwards.
    if not existing.empty:
        key = ["as_of", "ticker", "bucket", "setup"]
        seen = set(map(tuple, existing[key].values))
        mask = [tuple(r) not in seen for r in fresh[key].values]
        fresh = fresh[mask]
    combined = pd.concat([existing, fresh], ignore_index=True) if not existing.empty else fresh
    combined.to_parquet(journal_path, index=False)
    print(f"journal: +{len(fresh)} new, {len(combined)} total "
          f"({combined['as_of'].nunique()} distinct as_of dates)")

    # ---- stamp outcomes ------------------------------------------------
    tickers = set(combined["ticker"])
    bars = store._read_table("bars")
    bars = bars[bars["ticker"].isin(tickers)].sort_values(["ticker", "date"])
    by_ticker = {t: g.reset_index(drop=True) for t, g in bars.groupby("ticker", sort=False)}
    bench = store.benchmark("0000-01-01", _FAR, as_of=_FAR)

    outcomes = evaluate(combined, by_ticker, benchmark=bench)
    out_path = os.path.join(data_dir, "lead_outcomes.parquet")
    outcomes.to_parquet(out_path, index=False)
    closed = int(outcomes["r_multiple"].notna().sum()) if not outcomes.empty else 0
    print(f"outcomes: {len(outcomes)} evaluable, {closed} closed, "
          f"{len(outcomes) - closed} still open -> {out_path}")

    if closed == 0:
        print("\nNo closed trades yet. Expectancy needs leads whose stop, target or")
        print("63-bar horizon has been reached — the first will close within days.")
        print(f"\ndone in {time.time() - t0:.0f}s")
        return 0

    print("\nEXPECTANCY BY BUCKET (closed trades only)")
    s = summarize(outcomes, by="bucket")
    print(f"  {'bkt':>4}{'closed':>8}{'open':>6}{'hit%':>7}{'avgW':>7}{'avgL':>7}"
          f"{'expR':>8}{'totR':>8}{'stop':>6}{'targ':>6}{'time':>6}")
    for _, r in s.iterrows():
        print(f"  {int(r['bucket']):>4}{int(r['closed']):>8}{int(r['open']):>6}"
              f"{r['hit_rate']*100:>6.0f}%{r['avg_win_R']:>7.2f}{r['avg_loss_R']:>7.2f}"
              f"{r['expectancy_R']:>+8.3f}{r['total_R']:>+8.1f}"
              f"{int(r['stopped']):>6}{int(r['targeted']):>6}{int(r['timed_out']):>6}")

    print("\nRETURN BY HORIZON (every lead measured at every horizon)")
    d = decay_by_horizon(outcomes)
    if not d.empty:
        cols = [c for c in d.columns if c.endswith("d") and not c.endswith("_n")]
        print(f"  {'bkt':>4}{'n':>6}" + "".join(f"{c:>9}" for c in cols))
        for _, r in d.iterrows():
            cells = "".join(f"{(r[c]*100 if pd.notna(r[c]) else float('nan')):>8.2f}%"
                            for c in cols)
            print(f"  {int(r['bucket']):>4}{int(r['n']):>6}{cells}")
        print("\n  A bucket whose best horizon is not the one it targets is filed wrong.")

    print(f"\ndone in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())

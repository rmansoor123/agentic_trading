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

from barstore.ledger import (by_conviction, journal_leads, evaluate, summarize,   # noqa: E402
                             decay_by_horizon, normalize_journal, rebase_levels,
                             JOURNAL_COLUMNS)
from barstore.adjust.engine import adjust_bars               # noqa: E402
from barstore.lab.universes import UNIVERSES                 # noqa: E402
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


def outcome_inputs(store: BarStore, journal: pd.DataFrame
                   ) -> tuple[pd.DataFrame, dict, dict]:
    """Bars per journaled ticker, adjusted as of the latest bar so a split inside a hold
    is not a move, on two bases:

    * total-return (splits + dividends) — for horizon returns, matching the lab and the
      total-return benchmark; identical to `store.history(t, start, end, as_of=end)`;
    * split-only — for the stop/target trade simulation, the basis of the journal's
      as-traded levels once `rebase_levels` puts them on today's split basis.

    Returns (rebased journal, total-return bars, split-only bars)."""
    end = str(store._read_table("bars")["date"].max())
    start = (pd.Timestamp(journal["as_of"].min()) - pd.Timedelta(days=5)).strftime("%Y-%m-%d")
    tickers = sorted(set(journal["ticker"]))
    ca = store._read_table("corporate_actions")
    ca = ca[ca["ticker"].isin(tickers) & (ca["ex_date"] <= end)]   # filtered once
    acts = {t: g for t, g in ca.groupby("ticker")}
    none = ca.iloc[0:0]
    by_ticker, trade_by_ticker = {}, {}
    for t in tickers:
        raw = store.history(t, start, end, as_of=end, adjusted=False)
        if raw.empty:
            continue
        a = acts.get(t, none)
        by_ticker[t] = adjust_bars(raw, store.actions_as_traded(t), end).reset_index(drop=True)
        trade_by_ticker[t] = adjust_bars(raw, a[a["type"] == "split"], end).reset_index(drop=True)
    splits = ca[(ca["type"] == "split") & ca["ticker"].isin(by_ticker)]
    return rebase_levels(journal, splits, end=end), by_ticker, trade_by_ticker


def lead_sources(data_dir: str) -> list[tuple[str, str]]:
    """(lead file, ledger source) for every book: the legacy leads and one per lab
    universe, so each universe's leads are journaled and scored as their own book."""
    out = [(os.path.join(data_dir, "leads_by_bucket.parquet"), "legacy")]
    out += [(os.path.join(data_dir, f"{u.leads_stem}.parquet"), u.source)
            for u in UNIVERSES.values()]
    return out


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    store = BarStore(data_dir)
    t0 = time.time()

    sources = lead_sources(data_dir)
    if not any(os.path.exists(path) for path, _ in sources):
        print("no leads to journal — run scripts/precompute_leads.py first")
        return 1

    journal_path = os.path.join(data_dir, "lead_journal.parquet")
    existing = (normalize_journal(pd.read_parquet(journal_path))
                if os.path.exists(journal_path)
                else pd.DataFrame(columns=JOURNAL_COLUMNS))

    today = pd.Timestamp.now().strftime("%Y-%m-%d")
    version = _code_version()
    parts = []
    for path, source in sources:
        if os.path.exists(path):
            part = journal_leads(pd.read_parquet(path), journaled_at=today,
                                 code_version=version, source=source)
            if not part.empty:
                parts.append(part)
    fresh = (pd.concat(parts, ignore_index=True) if parts
             else pd.DataFrame(columns=JOURNAL_COLUMNS))

    # Idempotent: re-running on the same as_of must not duplicate rows, since the
    # nightly may run more than once and a duplicated lead would double-count in every
    # aggregate afterwards.
    if not existing.empty:
        key = ["as_of", "ticker", "bucket", "setup", "direction", "source"]
        seen = set(map(tuple, existing[key].values))
        mask = [tuple(r) not in seen for r in fresh[key].values]
        fresh = fresh[mask]
    combined = pd.concat([existing, fresh], ignore_index=True) if not existing.empty else fresh
    combined.to_parquet(journal_path, index=False)
    print(f"journal: +{len(fresh)} new, {len(combined)} total "
          f"({combined['as_of'].nunique()} distinct as_of dates)")

    # ---- stamp outcomes ------------------------------------------------
    rebased, by_ticker, trade_by_ticker = outcome_inputs(store, combined)
    bench = store.benchmark("0000-01-01", _FAR, as_of=_FAR)

    outcomes = evaluate(rebased, by_ticker, benchmark=bench,
                        trade_bars_by_ticker=trade_by_ticker)
    if not outcomes.empty:
        outcomes["book"] = (outcomes["source"] + ":b" + outcomes["bucket"].astype(int).astype(str)
                            + ":" + outcomes["direction"])
    out_path = os.path.join(data_dir, "lead_outcomes.parquet")
    outcomes.to_parquet(out_path, index=False)
    closed = int(outcomes["r_multiple"].notna().sum()) if not outcomes.empty else 0
    print(f"outcomes: {len(outcomes)} evaluable, {closed} closed, "
          f"{len(outcomes) - closed} still open -> {out_path}")

    if closed == 0:
        print("\nNo closed trades yet. Expectancy needs leads whose stop, target or")
        print("holding horizon (63 bars for legacy leads) has been reached — the first will close within days.")
        print(f"\ndone in {time.time() - t0:.0f}s")
        return 0

    print("\nEXPECTANCY BY BOOK (source:bucket:side) (closed trades only)")
    s = summarize(outcomes, by="book")
    print(f"  {'book':<18}{'closed':>8}{'open':>6}{'hit%':>7}{'avgW':>7}{'avgL':>7}"
          f"{'expR':>8}{'totR':>8}{'stop':>6}{'targ':>6}{'time':>6}")
    for _, r in s.iterrows():
        print(f"  {r['book']:<18}{int(r['closed']):>8}{int(r['open']):>6}"
              f"{r['hit_rate']*100:>6.0f}%{r['avg_win_R']:>7.2f}{r['avg_loss_R']:>7.2f}"
              f"{r['expectancy_R']:>+8.3f}{r['total_R']:>+8.1f}"
              f"{int(r['stopped']):>6}{int(r['targeted']):>6}{int(r['timed_out']):>6}")

    print("\nRETURN BY HORIZON (every lead measured at every horizon)")
    d = decay_by_horizon(outcomes, by="book")
    if not d.empty:
        cols = [c for c in d.columns if c.endswith("d") and not c.endswith("_n")]
        print(f"  {'book':<18}{'n':>6}" + "".join(f"{c:>9}" for c in cols))
        for _, r in d.iterrows():
            cells = "".join(f"{(r[c]*100 if pd.notna(r[c]) else float('nan')):>8.2f}%"
                            for c in cols)
            print(f"  {r['book']:<18}{int(r['n']):>6}{cells}")
        print("\n  A bucket whose best horizon is not the one it targets is filed wrong.")

    for v, g in outcomes.groupby("score_version", sort=True):
        print_conviction(g, int(v))
    print(f"\ndone in {time.time() - t0:.0f}s")
    return 0


def print_conviction(outcomes: pd.DataFrame, version: int) -> None:
    """Results by conviction tier and side: High should beat Medium should beat Low."""
    t = by_conviction(outcomes, by=["tier", "direction"])
    if t.empty:
        return
    print(f"\nBY CONVICTION, SCORE VERSION {version} (excess vs SPY, mean / share that beat SPY)")
    print(f"  {'tier':<10}{'side':<7}{'n':>6}" + "".join(f"{h:>15}" for h in ("1d", "3d", "5d", "10d"))
          + f"{'hold':>9}{'win%':>7}")
    for _, r in t.iterrows():
        cells = "".join(
            f"{(r[f'{h}d'] * 100):>+7.2f}% {r[f'{h}d_beat'] * 100:>4.0f}%  " if pd.notna(r[f"{h}d"])
            else f"{'-':>15}" for h in (1, 3, 5, 10))
        hold = f"{r['hold'] * 100:>+8.2f}%" if pd.notna(r["hold"]) else f"{'-':>9}"
        win = f"{r['win_rate'] * 100:>6.0f}%" if pd.notna(r["win_rate"]) else f"{'-':>7}"
        print(f"  {r['tier']:<10}{r['direction']:<7}{int(r['n']):>6}{cells}{hold}{win}")


if __name__ == "__main__":
    sys.exit(main())

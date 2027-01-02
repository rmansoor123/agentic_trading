# scripts/precompute_book.py
"""Nightly: the Daily Book on probation (spec docs/superpowers/specs/2026-12-19-daily-book-design.md,
addendum 2 part A).

Builds today's book for both universes and both construction variants with the replay's
own code and the signals the latest replay chose (data/book/runs/<date>_chosen.json),
appends it to data/book/journal.parquet, scores every journaled day whose return is known
(next open to the open after) into data/book/track.parquet, and writes
data/book/live_meta.json (as-of, status, signals, the replay's test-period numbers).
No API calls. Never feeds the ideas or conviction.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_book.py
"""
from __future__ import annotations

import glob
import json
import os
import re
import sys
import time

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore import sessions                                      # noqa: E402
from barstore.book import live as L                               # noqa: E402
from barstore.book.inputs import FLOW, IND, attach                # noqa: E402
from barstore.book.replay import open_to_open, spy_open_to_open   # noqa: E402
from barstore.lab.event_signals import EVENT_COLUMNS, load_event_tables  # noqa: E402
from barstore.lab.leader_signals import LEADER_COLUMNS, load_leader_context  # noqa: E402
from barstore.lab.panel import build_lab_panel, load_adjusted_bars, load_benchmark  # noqa: E402
from barstore.store.barstore import BarStore                       # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SESSIONS_BACK = 320          # a year of warm-up for 252-day metrics, as the lab leads
RUN_RE = re.compile(r"(\d{4}-\d{2}-\d{2})_chosen\.json$")
EXTRA_COLUMNS = {FLOW.column, IND.column}
VERDICT_BOOKS = ("unconstrained", "sector_neutral")


def latest_replay(book_dir: str) -> str | None:
    """Date of the newest untagged replay run (tagged runs, e.g. v2, are research)."""
    runs = sorted(m.group(1) for p in glob.glob(os.path.join(book_dir, "runs", "*_chosen.json"))
                  if (m := RUN_RE.search(os.path.basename(p))))
    return runs[-1] if runs else None


def _write_parquet(df: pd.DataFrame, path: str) -> None:
    df.to_parquet(path + ".tmp", index=False)
    os.replace(path + ".tmp", path)


def _ref(r) -> dict:
    return {"pos_days": float(r.pos_days), "pos_months": float(r.pos_months),
            "sharpe": float(r.sharpe), "ann_return": float(r.ann_return),
            "worst_month": float(r.worst_month), "passed": bool(r.passed), "days": int(r.days)}


def replay_reference(run_dir: str, run: str) -> dict:
    path = os.path.join(run_dir, f"{run}_metrics.parquet")
    if not os.path.exists(path):
        return {}
    m = pd.read_parquet(path)
    m = m[m["period"] == "test"]
    out = {}
    v2_path = os.path.join(run_dir, f"{run}_v2_metrics.parquet")
    v2 = pd.read_parquet(v2_path) if os.path.exists(v2_path) else None
    for key, (label, _) in L.UNIVERSES.items():
        if v2 is not None:
            for variant, (_, book) in L.PROMOTED.get(key, {}).items():
                r = v2[(v2["period"] == "test") & (v2["universe"] == label) & (v2["book"] == book)]
                if len(r):
                    out[f"{key}:{variant}"] = _ref(next(r.itertuples()))
        for r in m[(m["universe"] == label) & m["book"].isin(VERDICT_BOOKS)].itertuples():
            out[f"{key}:{r.book}"] = _ref(r)
    return out


def run(data_dir: str, progress=print) -> dict:
    t0 = time.time()
    book_dir = os.path.join(data_dir, "book")
    run_dir = os.path.join(book_dir, "runs")
    rdate = latest_replay(book_dir)
    if rdate is None:
        progress("no Daily Book replay yet — run scripts/run_book_replay.py first")
        return {}
    with open(os.path.join(run_dir, f"{rdate}_chosen.json")) as f:
        chosen = json.load(f)
    selection = pd.read_parquet(os.path.join(run_dir, f"{rdate}_selection.parquet"))
    cands = {key: L.candidates(selection, chosen.get(label, []), label)
             for key, (label, _) in L.UNIVERSES.items()}
    columns = sorted({c.column for cs in cands.values() for c in cs} - EXTRA_COLUMNS | {"beta"})

    store = BarStore(data_dir)
    bars_all = store._read_table("bars")
    cov = sessions.session_coverage(bars_all)
    del bars_all
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index.tolist())
    as_of, start = days[-1], days[max(0, len(days) - SESSIONS_BACK)]
    secs = store._read_table("securities")
    common = set(secs.loc[secs["type"] == "common", "ticker"])
    tickers = sorted(t for t in store._ensure_bars_index() if t in common)
    progress(f"book {as_of}: replay {rdate}, {len(columns)} columns, {len(tickers)} tickers")
    bars = load_adjusted_bars(store, tickers, start, as_of, sessions=set(days))
    bench = load_benchmark(store, start, as_of, sessions=set(days))
    events = load_event_tables(data_dir) if any(c in EVENT_COLUMNS for c in columns) else None
    leaders = load_leader_context(data_dir, secs) if any(c in LEADER_COLUMNS for c in columns) else None
    panel = build_lab_panel(bars, bench, columns, horizons=(1,), keep_from=as_of,
                            events=events, leaders=leaders)
    panel = attach(panel[panel["date"] == as_of].reset_index(drop=True), bars, secs, data_dir)
    rets = open_to_open(bars)
    spy = spy_open_to_open(bench)
    del bars

    today = L.build_books(panel, cands, as_of)
    names = today.loc[(today["universe"] == L.DEFAULT[0]) & (today["variant"] == L.DEFAULT[1]) & (today["side"] != "hedge"), "ticker"]
    if len(names):                                   # the signals behind each pick, for the Trading system page
        _write_parquet(L.explain(panel, cands[L.DEFAULT[0]], names).assign(as_of=as_of), os.path.join(book_dir, "parts.parquet"))
    spath = os.path.join(book_dir, "scores_live.parquet")
    kept = L.add_scores(pd.read_parquet(spath) if os.path.exists(spath) else None, L.all_scores(panel, cands[L.DEFAULT[0]], as_of, pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds")))
    if len(kept):
        _write_parquet(kept, spath)
    jpath = os.path.join(book_dir, "journal.parquet")
    journal = pd.read_parquet(jpath) if os.path.exists(jpath) else None
    from barstore.opportunity.journal import opens_at
    stamp = pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds")
    there = journal is not None and (journal["as_of"].astype(str) == as_of).any()
    if there and stamp >= opens_at(as_of):
        progress(f"book {as_of}: its open has passed, so the book written before it stays")
        today = today.iloc[:0]
    journal = L.append_journal(journal, today)
    os.makedirs(book_dir, exist_ok=True)
    _write_parquet(journal, jpath)
    rpath, logs = os.path.join(book_dir, "recorded.parquet"), os.path.join(ROOT, "scripts", "eod.log")
    log = open(logs, errors="replace").read() if os.path.exists(logs) else ""
    when = L.times(pd.read_parquet(rpath) if os.path.exists(rpath) else None, as_of, stamp, len(today) > 0, log)
    _write_parquet(when, rpath)
    track = L.score_track(journal, rets, spy)
    tpath = os.path.join(book_dir, "track.parquet")
    if os.path.exists(tpath):
        # days older than this run's return window stay as first scored
        old = pd.read_parquet(tpath)
        key = ["as_of", "universe", "variant"]
        old = old[~old.set_index(key).index.isin(track.set_index(key).index)]
        track = pd.concat([old, track], ignore_index=True).sort_values(key).reset_index(drop=True)
    _write_parquet(track, tpath)

    meta = {"as_of": as_of, "replay": rdate, "status": L.STATUS,
            "default": {"universe": L.DEFAULT[0], "variant": L.DEFAULT[1]},
            "signals": {k: [c.name for c in cs] for k, cs in cands.items()},
            "replay_test": replay_reference(run_dir, rdate),
            "built_at": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds")}
    with open(os.path.join(book_dir, "live_meta.json.tmp"), "w") as f:
        json.dump(meta, f, indent=1)
    os.replace(os.path.join(book_dir, "live_meta.json.tmp"), os.path.join(book_dir, "live_meta.json"))
    n = today.groupby(["universe", "variant", "side"]).size().to_dict() if not today.empty else {}
    progress(f"book {as_of}: {len(n)} legs built ({n}); {len(track)} scored day-books; "
             f"{time.time() - t0:.0f}s")
    return {"as_of": as_of, "today": today, "track": track}


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    run(data_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())

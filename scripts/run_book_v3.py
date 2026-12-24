# scripts/run_book_v3.py
"""Daily Book replay v3 — do earnings-trend signals improve the long side?

Pre-registered: docs/superpowers/specs/2026-12-19-daily-book-design.md, addendum 3. Uses the
signals the first replay chose (nothing is re-selected). No API calls. Writes
data/book/runs/<date>_v3.md, _v3_metrics.parquet and _v3_daily.parquet; the live book does
not read them.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_book_v3.py [--limit N] [--out DIR]
"""
from __future__ import annotations

import json
import os
import sys
import time

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

from barstore import sessions                                     # noqa: E402
from barstore.book import construct as C                         # noqa: E402
from barstore.book import live as L                               # noqa: E402
from barstore.book.composite import Candidate, composite, select_sided  # noqa: E402
from barstore.book.inputs import FLOW, IND, attach                # noqa: E402
from barstore.book.replay import book_returns, open_to_open, spy_open_to_open  # noqa: E402
from barstore.lab.event_signals import load_event_tables          # noqa: E402
from barstore.lab.leader_signals import LEADER_COLUMNS, load_leader_context  # noqa: E402
from barstore.lab.panel import (build_lab_panel, load_adjusted_bars,  # noqa: E402
                                load_benchmark, prepare_returns)
from barstore.lab.verdict import newey_west_t                     # noqa: E402
from barstore.store.barstore import BarStore                      # noqa: E402
from run_book_replay import (EMBARGO, HORIZONS, PROMOTE_TRAIN_SHARPE, TEST_START,  # noqa: E402
                             _metrics_rows)

BASE_RUN = "2026-12-18"
YEARS = 13.0
BEAT = Candidate("beat_streak", "beat_streak", 1, "earnings")
SUE = Candidate("sue_yoy", "sue_yoy", 1, "earnings")
LONG_EXTRAS = {"current": [], "v3_beat": [BEAT], "v3_trend": [BEAT, SUE]}
PRIMARY = ("all", "v3_beat:sector_neutral", "current:sector_neutral")
MIN_DIFF_T, DIFF_LAG = 2.0, 6


def compare(a: pd.DataFrame, b: pd.DataFrame) -> dict:
    """Daily difference a - b over the dates both have: mean per period and Newey-West t."""
    d = (a["total"] - b["total"]).dropna()
    return {"diff_train_bps": float(d[d.index < TEST_START].mean() * 1e4),
            "diff_test_bps": float(d[d.index >= TEST_START].mean() * 1e4),
            "diff_t": newey_west_t(d, DIFF_LAG)}


def verdict(gate_passed: bool, m: pd.DataFrame, diff_t: float, book: str, ref: str) -> list[str]:
    """Reasons the primary book is not promoted (empty = promoted)."""
    x = m.set_index(["book", "period"])
    out = [] if gate_passed else ["beat_streak long leg fails the train gate"]
    if not bool(x.at[(book, "test"), "passed"]):
        out.append("test pass bar: " + x.at[(book, "test"), "reasons"])
    if not x.at[(book, "train"), "sharpe"] >= PROMOTE_TRAIN_SHARPE:
        out.append(f"train Sharpe {x.at[(book, 'train'), 'sharpe']:.2f} < 1.0")
    for p in ("train", "test"):
        a, b = x.at[(book, p), "sharpe"], x.at[(ref, p), "sharpe"]
        if not a > b:
            out.append(f"{p} Sharpe {a:.2f} does not beat current {b:.2f}")
    if not diff_t >= MIN_DIFF_T:
        out.append(f"difference t {diff_t:.2f} < 2.0")
    return out


def run_universe(panel, chosen, rets, spy, progress) -> tuple[pd.DataFrame, dict, pd.DataFrame]:
    regime = panel.groupby("date")["regime"].first()
    train = sorted(d for d in panel["date"].unique() if d < TEST_START)
    train = set(train[:max(0, len(train) - EMBARGO)])
    gate = select_sided(panel[panel["date"].isin(train)], [BEAT, SUE], regime, HORIZONS)
    base = panel[["date", "ticker", "sector", "beta"]]
    short = composite(panel, chosen + [IND])["score"].to_numpy()
    daily, rows = {}, []
    for name, extra in LONG_EXTRAS.items():
        cols = {"score": short} if not extra else {
            "score_long": composite(panel, chosen + [IND] + extra)["score"].to_numpy(),
            "score_short": short}
        for v, builder in L.VARIANTS.items():
            pos = builder(base.assign(**cols))
            daily[f"{name}:{v}"] = br = book_returns(pos, rets, spy, C.hedge(pos))
            rows += _metrics_rows(f"{name}:{v}", br, regime)
        progress(f"  {name} done")
    m = pd.DataFrame(rows)
    for b in daily:
        for k, x in compare(daily[b], daily["current:" + b.split(":")[1]]).items():
            m.loc[m["book"] == b, k] = x
    return m, daily, gate


def render(end: str, res: dict, reasons: list[str]) -> str:
    out = [f"# Daily Book replay v3 — {end}", "",
           "Pre-registered: docs/superpowers/specs/2026-12-19-daily-book-design.md, addendum 3.", "",
           f"**{'PROMOTED to probation' if not reasons else 'NOT promoted'}** — {PRIMARY[1]}, all stocks.", ""]
    out += [f"- {r}" for r in reasons]
    for key, (m, _, gate) in res.items():
        out += ["", f"## {L.UNIVERSES[key][0]}", "",
                "| Book | Period | Days + | Months + | Ann. return | Sharpe | Worst month | Long / short / hedge "
                "| Pass bar | Diff vs current, bps/day | Diff t (all years) |", "|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in m.itertuples():
            cur = r.book.startswith("current")
            diff = r.diff_train_bps if r.period == "train" else r.diff_test_bps
            out.append(f"| {r.book} | {r.period} | {r.pos_days:.1%} | {r.pos_months:.1%} | {r.ann_return:.1%} | "
                       f"{r.sharpe:.2f} | {r.worst_month:.1%} | {r.long_ann:.1%} / {r.short_ann:.1%} / {r.hedge_ann:.1%} | "
                       f"{'pass' if r.passed else 'fail'} | {'—' if cur else f'{diff:+.2f}'} | "
                       f"{'—' if cur else f'{r.diff_t:.2f}'} |")
        out += ["", "Train-only legs (near-pass bar t >= 2):", "", "| Signal | Leg | Horizon | t | Periods + | Passed | Reasons |",
                "|---|---|---|---|---|---|---|"]
        out += [f"| {g.signal} | {g.leg} | {g.horizon} | {g.t:.2f} | {g.positive_periods}/5 | "
                f"{'yes' if g.passed else 'no'} | {g.reasons} |" for g in gate.itertuples()]
    return "\n".join(out) + "\n"


def run(data_dir: str, limit: int | None = None, out_dir: str | None = None, progress=print) -> str:
    t0 = time.time()
    runs = os.path.join(data_dir, "book", "runs")
    with open(os.path.join(runs, f"{BASE_RUN}_chosen.json")) as f:
        names = json.load(f)
    selection = pd.read_parquet(os.path.join(runs, f"{BASE_RUN}_selection.parquet"))
    cands = {k: L.candidates(selection, names[label], label) for k, (label, _) in L.UNIVERSES.items()}
    columns = sorted({c.column for cs in cands.values() for c in cs} - {FLOW.column, IND.column}
                     | {"beta", BEAT.column, SUE.column})
    store = BarStore(data_dir)
    cov = sessions.session_coverage(store._read_table("bars"))
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index.tolist())
    end, n = days[-1], int(YEARS * 252)
    first, load = days[max(0, len(days) - n)], days[max(0, len(days) - n - 300)]
    secs = store._read_table("securities")
    common = set(secs.loc[secs["type"] == "common", "ticker"])
    tickers = sorted(t for t in store._ensure_bars_index() if t in common)[:limit]
    progress(f"{len(tickers)} tickers {load}..{end}, columns {columns}")
    bars = load_adjusted_bars(store, tickers, load, end, sessions=set(days))
    bench = load_benchmark(store, load, end, sessions=set(days))
    leaders = load_leader_context(data_dir, secs) if any(c in LEADER_COLUMNS for c in columns) else None
    panel = build_lab_panel(bars, bench, columns, horizons=HORIZONS, keep_from=first,
                            events=load_event_tables(data_dir), leaders=leaders)
    panel = attach(panel, bars, secs, data_dir)
    rets, spy = open_to_open(bars), spy_open_to_open(bench)
    del bars
    progress(f"panel {len(panel):,} rows, {panel['date'].nunique()} dates ({time.time() - t0:.0f}s)")
    res = {}
    for key, (label, cap) in L.UNIVERSES.items():
        if cap:
            panel = prepare_returns(panel[panel["cap"] >= cap].copy(), HORIZONS)
        progress(f"[{label}]")
        res[key] = run_universe(panel, cands[key], rets, spy, progress)
        progress(f"[{label}] done ({time.time() - t0:.0f}s)")
    uni, book, ref = PRIMARY
    m, _, gate = res[uni]
    ok = bool(gate[(gate["signal"] == BEAT.name) & (gate["leg"] == "long")]["passed"].any())
    reasons = verdict(ok, m, float(m.loc[m["book"] == book, "diff_t"].iloc[0]), book, ref)
    md = render(end, res, reasons)
    out_dir = out_dir or runs
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.join(out_dir, f"{end}_v3")
    with open(stem + ".md", "w") as f:
        f.write(md)
    pd.concat([r[0].assign(universe=k) for k, r in res.items()]).to_parquet(stem + "_metrics.parquet")
    pd.concat([d.rename_axis("date").reset_index().assign(universe=k, book=b)
               for k, r in res.items() for b, d in r[1].items()]).to_parquet(stem + "_daily.parquet")
    progress(f"done in {time.time() - t0:.0f}s — {stem}.md")
    return md


def main() -> int:
    a = sys.argv[1:]
    opt = lambda k: a[a.index(k) + 1] if k in a else None       # noqa: E731
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    print(run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(root, "data")),
              limit=int(opt("--limit")) if opt("--limit") else None, out_dir=opt("--out")))
    return 0


if __name__ == "__main__":
    sys.exit(main())

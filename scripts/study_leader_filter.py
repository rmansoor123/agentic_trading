# scripts/study_leader_filter.py
"""Would leaving market leaders out of the passing short signals improve them?
(spec docs/superpowers/specs/2026-12-19-market-view-design.md, C2)

For every short signal that currently passes in the universe's lab results, the short leg
is recomputed with leaders removed (barstore.lab.filters.leader_mask) and judged with the
lab's own pass bar. No API calls. Writes <lab dir>/runs/<date>_leader_filter.md.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/study_leader_filter.py [--universe all|large]
"""
from __future__ import annotations

import os
import sys
import time

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore import sessions                                      # noqa: E402
from barstore.events.tables import EventStore                     # noqa: E402
from barstore.lab.catalog import TABLE_FAMILY, full_registry      # noqa: E402
from barstore.lab.event_signals import load_event_tables          # noqa: E402
from barstore.lab.filters import filtered_short_leg, leader_mask  # noqa: E402
from barstore.lab.leader_signals import load_leader_context       # noqa: E402
from barstore.lab.legs import leg_series, signal_ranks            # noqa: E402
from barstore.lab.panel import build_lab_panel, load_adjusted_bars, load_benchmark  # noqa: E402
from barstore.lab.registry import BUCKET_HORIZONS                 # noqa: E402
from barstore.lab.universes import share_counts, universe         # noqa: E402
from barstore.lab.verdict import judge                            # noqa: E402
from barstore.store.barstore import BarStore                      # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(data_dir: str, universe_name: str = "all", years: float = 13.0, progress=print,
        results_path: str | None = None) -> str:
    t0 = time.time()
    uni = universe(universe_name)
    lab_dir = os.path.join(data_dir, uni.lab_subdir)
    res = pd.read_parquet(results_path or os.path.join(lab_dir, "results.parquet"))
    shorts = res[res["passed"] & (res["side"] == "short")]
    if shorts.empty:
        return f"no passing short signals in {lab_dir}"
    reg = full_registry()
    store = BarStore(data_dir)
    bars_all = store._read_table("bars")
    cov = sessions.session_coverage(bars_all)
    del bars_all
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index.tolist())
    end = days[-1]
    n_eval = int(years * 252)
    eval_start = days[max(0, len(days) - n_eval)]
    load_start = days[max(0, len(days) - n_eval - 300)]
    secs = store._read_table("securities")
    common = set(secs.loc[secs["type"] == "common", "ticker"])
    tickers = sorted(t for t in store._ensure_bars_index() if t in common)
    bars = load_adjusted_bars(store, tickers, load_start, end, sessions=set(days))
    bench = load_benchmark(store, load_start, end, sessions=set(days))
    cols = sorted({reg.get(s).column for s in shorts["signal"]} | {"rs_spy_63", "leader_dd"})
    needs_events = any(reg.get(s).family in TABLE_FAMILY.values() for s in shorts["signal"])
    events = load_event_tables(data_dir) if needs_events else None
    if events is not None:
        complete = EventStore(data_dir).complete()
        if not all(t in complete for t in TABLE_FAMILY):
            progress("note: some event tables are incomplete")
    shares = share_counts(secs) if uni.min_market_cap > 0 else None
    panel = build_lab_panel(bars, bench, cols, keep_from=eval_start, events=events,
                            min_market_cap=uni.min_market_cap, shares=shares,
                            leaders=load_leader_context(data_dir, secs))
    del bars
    progress(f"panel {len(panel):,} rows ({time.time() - t0:.0f}s)")
    regime = panel.groupby("date")["regime"].first()
    lead = leader_mask(panel)
    share = float(lead.mean())
    L = [f"# Leader filter on the passing shorts — {uni.label}, {end}", "",
         f"Leaders = within 5% of the 52-week high while SPY is 5%+ off its high, or top-decile "
         f"63-day strength vs SPY ({share:.1%} of panel rows). Short leg = bottom fifth vs the "
         f"mean ranked name, as in the lab; 'after' drops leaders from the bottom fifth.", "",
         "| signal | bucket | leaders in bottom fifth | t before | t after | mean before | "
         "mean after | up before/after | down before/after | pass before/after |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    rows = []
    for _, r in shorts.sort_values(["bucket", "signal"]).iterrows():
        sig = reg.get(r["signal"])
        h = BUCKET_HORIZONS[int(r["bucket"])][0]
        ranks = signal_ranks(panel, sig.column, sig.orientation)
        before = leg_series(panel, ranks, h)["short"]
        after = filtered_short_leg(panel, ranks, h, lead)
        vb, va = judge(before, h, regime), judge(after, h, regime)
        bottom = ranks <= 0.2
        frac = float(lead[bottom].mean())
        rows.append({"signal": sig.name, "bucket": int(r["bucket"]), "t_before": vb.t,
                     "t_after": va.t, "mean_before": vb.mean, "mean_after": va.mean,
                     "passed_before": vb.passed, "passed_after": va.passed,
                     "leader_share": frac})
        L.append(f"| {sig.name} | {int(r['bucket'])} | {frac:.1%} | {vb.t:.2f} | {va.t:.2f} | "
                 f"{vb.mean:+.3%} | {va.mean:+.3%} | {vb.up_mean:+.3%} / {va.up_mean:+.3%} | "
                 f"{vb.down_mean:+.3%} / {va.down_mean:+.3%} | "
                 f"{'✅' if vb.passed else '—'} / {'✅' if va.passed else '—'} |")
    df = pd.DataFrame(rows)
    better = int((df["t_after"] > df["t_before"]).sum())
    L += ["", f"t rose in {better} of {len(df)} passing shorts.", ""]
    out = "\n".join(L)
    path = os.path.join(lab_dir, "runs", f"{end}_leader_filter.md")
    with open(path, "w") as f:
        f.write(out)
    df.to_parquet(path.replace(".md", ".parquet"), index=False)
    progress(f"done in {time.time() - t0:.0f}s — {path}")
    return out


def main() -> int:
    args = sys.argv[1:]
    name = args[args.index("--universe") + 1] if "--universe" in args else "all"
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    print(run(data_dir, name))
    return 0


if __name__ == "__main__":
    sys.exit(main())

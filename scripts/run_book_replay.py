# scripts/run_book_replay.py
"""Daily Book replay — the research check before the book can go live.

Pre-registered rules: docs/superpowers/specs/2026-12-19-daily-book-design.md (addendum).
Signals are chosen on the train years (before 2022) only; the verdict is the test years.
No API calls. Writes data/book/runs/<date>.md, <date>_daily.parquet (daily returns of
every book) and <date>_selection.parquet (the train verdict of every candidate signal).

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_book_replay.py [--years 13] [--limit N] [--tag NAME]
"""
from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import asdict

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore import sessions                                    # noqa: E402
from barstore.book import construct as C                         # noqa: E402
from barstore.book.composite import (Candidate, composite, select,  # noqa: E402
                                     select_sided, selected_by_leg, selected_candidates)
from barstore.book.inputs import FLOW, IND, attach                # noqa: E402
from barstore.book.replay import (book_returns, open_to_open, score,  # noqa: E402
                                  sector_pnl, spy_open_to_open)
from barstore.events.tables import EventStore                   # noqa: E402
from barstore.lab.catalog import TABLE_FAMILY, default_registry, full_registry  # noqa: E402
from barstore.lab.event_signals import load_event_tables         # noqa: E402
from barstore.lab.leader_signals import load_leader_context      # noqa: E402
from barstore.lab.panel import (build_lab_panel, load_adjusted_bars,  # noqa: E402
                                load_benchmark, prepare_returns)
from barstore.store.barstore import BarStore                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST_START = "2022-01-01"
EMBARGO = 10                     # sessions cut from the end of train (5-day windows + gap)
HORIZONS = (2, 5)
LARGE_CAP = 2e9
VERDICT_BOOKS = ("unconstrained", "sector_neutral")
V2_SCORES = ("v2_industry", "v2_sided", "v2_sided_gated")
V2_BOOKS = tuple(f"{s}:{v}" for s in V2_SCORES for v in VERDICT_BOOKS)
PROMOTE_TRAIN_SHARPE = 1.0       # addendum 2: six v2 books are tried
LEAN = 0.20                      # regime-lean sensitivity: extra SPY weight


def _metrics_rows(name: str, daily: pd.DataFrame, regime: pd.Series) -> list[dict]:
    rows = []
    for period, part in (("train", daily[daily.index < TEST_START]),
                         ("test", daily[daily.index >= TEST_START])):
        if len(part) < 30:
            continue
        sc = score(part["total"], part["spy"], regime)
        d = asdict(sc)
        d["reasons"] = "; ".join(sc.reasons)
        rows.append({"book": name, "period": period, **d,
                     "long_ann": part["long"].mean() * 252, "short_ann": part["short"].mean() * 252,
                     "hedge_ann": part["hedge"].mean() * 252})
    return rows


def run_universe(label: str, panel: pd.DataFrame, cands: list[Candidate], rets: pd.DataFrame,
                 spy: pd.Series, macro_regime: pd.Series | None, progress) -> dict:
    t0 = time.time()
    regime = panel.groupby("date")["regime"].first()
    dates = sorted(panel["date"].unique())
    train_dates = [d for d in dates if d < TEST_START]
    train_dates = train_dates[:max(0, len(train_dates) - EMBARGO)]
    train = panel[panel["date"].isin(set(train_dates))]
    progress(f"[{label}] selecting on {len(train_dates)} train dates, {len(cands)} candidates")
    base_cands = [c for c in cands if c.column != IND.column]
    sel = select(train, base_cands, regime)
    chosen = selected_candidates(sel)
    progress(f"[{label}] selected {len(chosen)}: {', '.join(c.name for c in chosen)} "
             f"({time.time() - t0:.0f}s)")
    sel2 = select_sided(train, base_cands, regime)          # replay v2 (addendum 2)
    del train
    long_c, short_c = selected_by_leg(sel2, "long"), selected_by_leg(sel2, "short")
    progress(f"[{label}] v2 long leg {len(long_c)}: {', '.join(c.name for c in long_c)}; "
             f"short leg {len(short_c)}: {', '.join(c.name for c in short_c)} "
             f"({time.time() - t0:.0f}s)")

    comp = composite(panel, chosen)
    base = panel[["date", "ticker", "sector", "industry", "beta", IND.column]].copy()
    daily: dict[str, pd.DataFrame] = {}
    metrics: list[dict] = []
    sectors: dict[str, pd.Series] = {}

    def run_book(name, scores, builder=C.unconstrained, lean=None, sided=None, gate=False):
        if sided is not None:
            df = base.assign(score_long=sided[0].to_numpy(), score_short=sided[1].to_numpy())
            if gate:
                df = C.industry_gate(df, IND.column)
        else:
            df = base.assign(score=scores.to_numpy())
        pos = builder(df)
        h = C.hedge(pos)
        if lean is not None:
            h = h.add(lean.reindex(h.index).fillna(0.0), fill_value=0.0)
        br = book_returns(pos, rets, spy, h)
        daily[name] = br
        metrics.extend(_metrics_rows(name, br, regime))
        return pos, br

    for vname, builder in (("unconstrained", C.unconstrained), ("sector_neutral", C.sector_neutral)):
        pos, br = run_book(vname, comp["score"], builder)
        test_pos = pos[pos["date"] >= TEST_START]
        sectors[vname] = sector_pnl(test_pos, rets)
        # unhedged sides alone (the idea list's exposure)
        for side in ("short", "long"):
            p = pos[pos["side"] == side]
            b = book_returns(p, rets, spy, None)
            daily[f"{vname}:{side}_only_unhedged"] = b
            metrics.extend(_metrics_rows(f"{vname}:{side}_only_unhedged", b, regime))
        progress(f"[{label}] {vname} done ({time.time() - t0:.0f}s)")

    # one book per group (unconstrained construction)
    for g in [c for c in comp.columns if c.startswith("g_")]:
        run_book(f"group:{g[2:]}", comp[g])
    # sensitivity variants (labelled; not the verdict)
    if macro_regime is not None:
        lean = macro_regime.map({"risk-on": LEAN, "risk-off": -LEAN}).fillna(0.0)
        run_book("sensitivity:regime_lean", comp["score"], lean=lean)
    if IND.column in panel.columns and panel[IND.column].notna().any():
        comp_ind = composite(panel, chosen + [IND])
        run_book("sensitivity:industry_tilt", comp_ind["score"])

    # replay v2 (addendum 2): industry group, side-specific selection, industry gate
    extra = [IND] if IND.column in panel.columns and panel[IND.column].notna().any() else []
    s_ind = composite(panel, chosen + extra)["score"]
    s_long = composite(panel, (long_c or chosen) + extra)["score"]
    s_short = composite(panel, (short_c or chosen) + extra)["score"]
    for vname, builder in (("unconstrained", C.unconstrained), ("sector_neutral", C.sector_neutral)):
        run_book(f"v2_industry:{vname}", s_ind, builder)
        run_book(f"v2_sided:{vname}", None, builder, sided=(s_long, s_short))
        run_book(f"v2_sided_gated:{vname}", None, builder, sided=(s_long, s_short), gate=True)
        progress(f"[{label}] v2 {vname} done ({time.time() - t0:.0f}s)")
    progress(f"[{label}] all books done ({time.time() - t0:.0f}s)")
    selection = pd.concat([sel.assign(leg="both"), sel2], ignore_index=True)
    return {"selection": selection.assign(universe=label),
            "metrics": promote(pd.DataFrame(metrics)).assign(universe=label),
            "daily": daily, "sectors": sectors, "chosen": [c.name for c in chosen],
            "chosen_long": [c.name for c in long_c], "chosen_short": [c.name for c in short_c]}


def promote(m: pd.DataFrame) -> pd.DataFrame:
    """Addendum 2: a v2 book is promoted when it passes on test AND has train Sharpe >=
    PROMOTE_TRAIN_SHARPE. First-replay books keep their plain verdict."""
    m = m.copy()
    train = m[m["period"] == "train"].set_index("book")["sharpe"]
    m["train_sharpe"] = m["book"].map(train)
    m["promoted"] = (m["period"] == "test") & m["book"].isin(V2_BOOKS) & m["passed"] \
        & (m["train_sharpe"] >= PROMOTE_TRAIN_SHARPE)
    return m


def _pct(x):
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.1%}"


def render(run_date: str, out: dict[str, dict], info: dict) -> str:
    L = [f"# Daily Book replay — {run_date}", "",
         f"Train: sessions before {TEST_START} (selection only); test: {TEST_START} onward. "
         f"{info['years']} years, {info['tickers']:,} tickers. Rules pre-registered in "
         "docs/superpowers/specs/2026-12-19-daily-book-design.md (addendum).", "",
         "Pass bar (test): >= 55% positive days, >= 75% positive months, Sharpe >= 1.5, "
         "positive in up- and down-market days.", ""]
    for label, res in out.items():
        m = res["metrics"]
        L += [f"## Universe: {label}", "",
              f"Selected signals ({len(res['chosen'])}): {', '.join(res['chosen']) or 'none'}", "",
              f"v2 long-leg signals ({len(res['chosen_long'])}): {', '.join(res['chosen_long']) or 'none'}", "",
              f"v2 short-leg signals ({len(res['chosen_short'])}): {', '.join(res['chosen_short']) or 'none'}", ""]
        L += ["| Book | Period | Days + | Weeks + | Months + | Ann. return | Vol | Sharpe | Worst month "
              "| Longest losing streak | Up-mkt bps/day | Down-mkt bps/day | Net beta | Long / short / hedge ann. | Verdict |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in m.itertuples():
            verdict = "PASS" if r.passed else "fail"
            if r.book in V2_BOOKS and r.period == "test":
                verdict = "PROMOTED" if r.promoted else ("pass, train Sharpe < 1" if r.passed else "fail")
            elif not (r.book in VERDICT_BOOKS and r.period == "test"):
                verdict = "—" if r.period == "train" else ("(info)" if r.passed is False else "(info) pass")
            L.append(f"| {r.book} | {r.period} | {_pct(r.pos_days)} | {_pct(r.pos_weeks)} | {_pct(r.pos_months)} | "
                     f"{_pct(r.ann_return)} | {_pct(r.ann_vol)} | {r.sharpe:.2f} | {_pct(r.worst_month)} | "
                     f"{r.longest_losing_streak} | {r.up_mean * 1e4:+.1f} | {r.down_mean * 1e4:+.1f} | "
                     f"{r.net_beta:+.2f} | {_pct(r.long_ann)} / {_pct(r.short_ann)} / {_pct(r.hedge_ann)} | {verdict} |")
        for v in VERDICT_BOOKS + V2_BOOKS:
            row = m[(m["book"] == v) & (m["period"] == "test")]
            if len(row) and not bool(row.iloc[0]["passed"]):
                L += ["", f"{v} fails: {row.iloc[0]['reasons']}"]
        for v, s in res["sectors"].items():
            s = s.sort_values()
            L += ["", f"Sector P&L, {v}, test period (sum of daily weight x return): "
                  + ", ".join(f"{k} {x:+.1%}" for k, x in s.items())]
        sel = res["selection"]
        sel = sel[sel["leg"] == "both"]
        top = sel.sort_values("t", ascending=False).drop_duplicates("signal")
        L += ["", "Train selection (best horizon per signal; selected = passes t >= 2 bar at 2 or 5 days):", "",
              "| Signal | Group | Horizon | t | Periods + | Up | Down | Selected | Reasons |", "|---|---|---|---|---|---|---|---|---|"]
        for r in top.itertuples():
            L.append(f"| {r.signal} | {r.group} | {r.horizon} | {r.t:.2f} | {r.positive_periods}/5 | "
                     f"{r.up_mean * 1e4:+.1f} | {r.down_mean * 1e4:+.1f} | {'yes' if r.selected else ''} | {r.reasons} |")
        L.append("")
    return "\n".join(L)


def run(data_dir: str, years: float = 13.0, limit: int | None = None, progress=print,
        tag: str | None = None) -> dict:
    t0 = time.time()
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
    if limit:
        tickers = tickers[:limit]
    progress(f"loading {len(tickers)} tickers {load_start}..{end}")
    bars = load_adjusted_bars(store, tickers, load_start, end, sessions=set(days))
    bench = load_benchmark(store, load_start, end, sessions=set(days))

    events = load_event_tables(data_dir)
    families = set()
    if events is not None:
        complete = EventStore(data_dir).complete()
        families = {TABLE_FAMILY[t] for t in TABLE_FAMILY if t in complete}
        if not families:
            events = None
    reg = full_registry(families=families) if events is not None else default_registry()
    cands = [Candidate(s.name, s.column, s.orientation, s.family) for s in reg.all()]
    cands += [FLOW, IND]
    leaders = load_leader_context(data_dir, secs)
    progress(f"event families: {sorted(families) or 'none'}; building panel")

    rets = open_to_open(bars)
    spy = spy_open_to_open(bench)
    panel = build_lab_panel(bars, bench, reg.columns(), horizons=HORIZONS,
                            keep_from=eval_start, events=events, leaders=leaders)
    panel = attach(panel, bars, secs, data_dir)
    del bars
    progress(f"panel {len(panel):,} rows, {panel['date'].nunique()} dates ({time.time() - t0:.0f}s)")

    mr = None
    rpath = os.path.join(data_dir, "macro", "regime.parquet")
    if os.path.exists(rpath):
        mr = pd.read_parquet(rpath).set_index("date")["regime"]

    out = {}
    out["all stocks"] = run_universe("all stocks", panel, cands, rets, spy, mr, progress)
    large = panel[panel["cap"] >= LARGE_CAP].copy()
    del panel
    large = prepare_returns(large, HORIZONS)          # winsorise within the large set
    out["large caps ($2B+)"] = run_universe("large caps ($2B+)", large, cands, rets, spy, mr, progress)

    run_date = f"{end}_{tag}" if tag else end
    odir = os.path.join(data_dir, "book", "runs")
    os.makedirs(odir, exist_ok=True)
    info = {"years": years, "tickers": len(tickers)}
    md = render(run_date, out, info)
    with open(os.path.join(odir, f"{run_date}.md"), "w") as f:
        f.write(md)
    frames = []
    for label, res in out.items():
        for name, d in res["daily"].items():
            frames.append(d.reset_index().rename(columns={"index": "date"}).assign(universe=label, book=name))
    pd.concat(frames, ignore_index=True).to_parquet(os.path.join(odir, f"{run_date}_daily.parquet"))
    pd.concat([r["selection"] for r in out.values()]).to_parquet(
        os.path.join(odir, f"{run_date}_selection.parquet"))
    pd.concat([r["metrics"] for r in out.values()]).to_parquet(
        os.path.join(odir, f"{run_date}_metrics.parquet"))
    with open(os.path.join(odir, f"{run_date}_chosen.json"), "w") as f:
        json.dump({k: v["chosen"] for k, v in out.items()}, f, indent=1)
    with open(os.path.join(odir, f"{run_date}_chosen_v2.json"), "w") as f:
        json.dump({k: {"long": v["chosen_long"], "short": v["chosen_short"]}
                   for k, v in out.items()}, f, indent=1)
    progress(f"done in {time.time() - t0:.0f}s — {odir}/{run_date}.md")
    return {"out": out, "summary": md}


def main() -> int:
    args = sys.argv[1:]
    years = float(args[args.index("--years") + 1]) if "--years" in args else 13.0
    limit = int(args[args.index("--limit") + 1]) if "--limit" in args else None
    tag = args[args.index("--tag") + 1] if "--tag" in args else None
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    print(run(data_dir, years=years, limit=limit, tag=tag)["summary"])
    return 0


if __name__ == "__main__":
    sys.exit(main())

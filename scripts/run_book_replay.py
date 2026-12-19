# scripts/run_book_replay.py
"""Daily Book replay — the research check before the book can go live.

Pre-registered rules: docs/superpowers/specs/2026-12-19-daily-book-design.md (addendum).
Signals are chosen on the train years (before 2022) only; the verdict is the test years.
No API calls. Writes data/book/runs/<date>.md, <date>_daily.parquet (daily returns of
every book) and <date>_selection.parquet (the train verdict of every candidate signal).

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_book_replay.py [--years 13] [--limit N]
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
                                     selected_candidates)
from barstore.book.replay import (book_returns, open_to_open, score,  # noqa: E402
                                  sector_pnl, spy_open_to_open)
from barstore.events.tables import EventStore                   # noqa: E402
from barstore.flow import finra                                  # noqa: E402
from barstore.flow import pressure as FP                         # noqa: E402
from barstore.lab.catalog import TABLE_FAMILY, default_registry, full_registry  # noqa: E402
from barstore.lab.event_signals import load_event_tables         # noqa: E402
from barstore.lab.leader_signals import load_leader_context      # noqa: E402
from barstore.lab.panel import (build_lab_panel, load_adjusted_bars,  # noqa: E402
                                load_benchmark, prepare_returns)
from barstore.lab.universes import share_counts                  # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST_START = "2022-01-01"
EMBARGO = 10                     # sessions cut from the end of train (5-day windows + gap)
HORIZONS = (2, 5)
LARGE_CAP = 2e9
FLOW = Candidate("short_of_consolidated_5", "short_of_consolidated_5", -1, "flow")
IND = Candidate("industry_momentum_6_1", "ind_mom_6_1", 1, "industry")
LEAN = 0.20                      # regime-lean sensitivity: extra SPY weight


def _flow_column(bars: pd.DataFrame, data_dir: str) -> pd.DataFrame:
    """short_of_consolidated_5 per (ticker, date), point-in-time (FINRA day D is seen
    from D+1, barstore.flow.pressure)."""
    sv = finra.ShortVolumeStore(data_dir).load(tickers=sorted(bars["ticker"].unique()))
    if sv.empty:
        return pd.DataFrame(columns=["ticker", "date", FLOW.column])
    by = {t: g for t, g in sv.groupby("ticker", sort=False)}
    parts = []
    for t, g in bars.groupby("ticker", sort=False):
        s = by.get(t)
        if s is None:
            continue
        g = g.sort_values("date")[["date", "volume"]].reset_index(drop=True)
        m = FP.short_volume_metrics(g, s[["date", "short_volume", "finra_volume"]])
        parts.append(pd.DataFrame({"ticker": t, "date": m["date"],
                                   FLOW.column: m[FLOW.column].astype("float32")}))
    return pd.concat(parts, ignore_index=True)


def _industry_momentum(data_dir: str, secs: pd.DataFrame) -> pd.DataFrame | None:
    path = os.path.join(data_dir, "macro", "industries.parquet")
    if not os.path.exists(path):
        return None
    ind = pd.read_parquet(path, columns=["level", "group", "date", "index_ew", "n"])
    ind = ind[ind["level"] == "industry"].sort_values(["group", "date"])
    lvl = ind["index_ew"].where(ind["n"] >= 5)
    g = lvl.groupby(ind["group"])
    ind = ind.assign(ind_mom_6_1=(g.shift(21) / g.shift(126) - 1.0).astype("float32"))
    ind = ind[["group", "date", "ind_mom_6_1"]].dropna()
    imap = secs.set_index("ticker")["industry"]
    return ind, imap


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
    sel = select(train, [c for c in cands if c.column != IND.column], regime)
    del train
    chosen = selected_candidates(sel)
    progress(f"[{label}] selected {len(chosen)}: {', '.join(c.name for c in chosen)} "
             f"({time.time() - t0:.0f}s)")

    comp = composite(panel, chosen)
    base = panel[["date", "ticker", "sector", "beta"]].copy()
    daily: dict[str, pd.DataFrame] = {}
    metrics: list[dict] = []
    sectors: dict[str, pd.Series] = {}

    def run_book(name, scores, builder=C.unconstrained, lean=None):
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
    progress(f"[{label}] all books done ({time.time() - t0:.0f}s)")
    return {"selection": sel.assign(universe=label), "metrics": pd.DataFrame(metrics).assign(universe=label),
            "daily": daily, "sectors": sectors, "chosen": [c.name for c in chosen]}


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
              f"Selected signals ({len(res['chosen'])}): {', '.join(res['chosen']) or 'none'}", ""]
        L += ["| Book | Period | Days + | Weeks + | Months + | Ann. return | Vol | Sharpe | Worst month "
              "| Longest losing streak | Up-mkt bps/day | Down-mkt bps/day | Net beta | Long / short / hedge ann. | Verdict |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in m.itertuples():
            verdict = "PASS" if r.passed else "fail"
            if not (r.book in ("unconstrained", "sector_neutral") and r.period == "test"):
                verdict = "—" if r.period == "train" else ("(info)" if r.passed is False else "(info) pass")
            L.append(f"| {r.book} | {r.period} | {_pct(r.pos_days)} | {_pct(r.pos_weeks)} | {_pct(r.pos_months)} | "
                     f"{_pct(r.ann_return)} | {_pct(r.ann_vol)} | {r.sharpe:.2f} | {_pct(r.worst_month)} | "
                     f"{r.longest_losing_streak} | {r.up_mean * 1e4:+.1f} | {r.down_mean * 1e4:+.1f} | "
                     f"{r.net_beta:+.2f} | {_pct(r.long_ann)} / {_pct(r.short_ann)} / {_pct(r.hedge_ann)} | {verdict} |")
        for v in ("unconstrained", "sector_neutral"):
            row = m[(m["book"] == v) & (m["period"] == "test")]
            if len(row) and not bool(row.iloc[0]["passed"]):
                L += ["", f"{v} fails: {row.iloc[0]['reasons']}"]
        for v, s in res["sectors"].items():
            s = s.sort_values()
            L += ["", f"Sector P&L, {v}, test period (sum of daily weight x return): "
                  + ", ".join(f"{k} {x:+.1%}" for k, x in s.items())]
        sel = res["selection"]
        top = sel.sort_values("t", ascending=False).drop_duplicates("signal")
        L += ["", "Train selection (best horizon per signal; selected = passes t >= 2 bar at 2 or 5 days):", "",
              "| Signal | Group | Horizon | t | Periods + | Up | Down | Selected | Reasons |", "|---|---|---|---|---|---|---|---|---|"]
        for r in top.itertuples():
            L.append(f"| {r.signal} | {r.group} | {r.horizon} | {r.t:.2f} | {r.positive_periods}/5 | "
                     f"{r.up_mean * 1e4:+.1f} | {r.down_mean * 1e4:+.1f} | {'yes' if r.selected else ''} | {r.reasons} |")
        L.append("")
    return "\n".join(L)


def run(data_dir: str, years: float = 13.0, limit: int | None = None, progress=print) -> dict:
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
    shares = share_counts(secs)
    cap = bars[["ticker", "date"]].assign(
        cap=bars["split_close"].astype("float64") * bars["ticker"].map(shares).astype("float64"))
    flow = _flow_column(bars, data_dir)
    panel = build_lab_panel(bars, bench, reg.columns(), horizons=HORIZONS,
                            keep_from=eval_start, events=events, leaders=leaders)
    del bars
    panel = panel.merge(cap, on=["ticker", "date"], how="left")
    panel = panel.merge(flow, on=["ticker", "date"], how="left")
    sector = secs.set_index("ticker")["sector"].replace({"Financials": "Financial Services"})
    panel["sector"] = panel["ticker"].map(sector).fillna("Unknown").replace("", "Unknown")
    im = _industry_momentum(data_dir, secs)
    if im is not None:
        ind, imap = im
        panel["_ind"] = panel["ticker"].map(imap)
        panel = panel.merge(ind.rename(columns={"group": "_ind"}), on=["_ind", "date"], how="left")
        panel = panel.drop(columns="_ind")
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

    run_date = end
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
    progress(f"done in {time.time() - t0:.0f}s — {odir}/{run_date}.md")
    return {"out": out, "summary": md}


def main() -> int:
    args = sys.argv[1:]
    years = float(args[args.index("--years") + 1]) if "--years" in args else 13.0
    limit = int(args[args.index("--limit") + 1]) if "--limit" in args else None
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    print(run(data_dir, years=years, limit=limit)["summary"])
    return 0


if __name__ == "__main__":
    sys.exit(main())

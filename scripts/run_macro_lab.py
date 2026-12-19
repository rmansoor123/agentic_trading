# scripts/run_macro_lab.py
"""Macro and industry lab (spec docs/superpowers/specs/2026-12-19-market-view-design.md, B).

Weekly, after scripts/update_macro.py. No API calls. Writes:
    data/macro/runs/<date>.md                 scorecard
    data/macro/runs/<date>_inputs.parquet     every macro input x target x horizon
    data/macro/runs/<date>_industries.parquet industry signals, lab format
    data/macro/regime.parquet                 daily composite score and regime label

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_macro_lab.py
"""
from __future__ import annotations

import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore import sessions                                      # noqa: E402
from barstore.macro import lab as ml                               # noqa: E402
from barstore.macro.series import SeriesStore                      # noqa: E402
from barstore.store.barstore import BarStore                       # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START = "1993-01-01"


def _hist(store, t, end, days):
    h = store.history(t, START, end, as_of=end)
    return h[h["date"].isin(days)].reset_index(drop=True) if not h.empty else h


def _pct(x):
    return "—" if pd.isna(x) else f"{x:+.2%}"


def _f(x, d=2):
    return "—" if pd.isna(x) else f"{x:.{d}f}"


def run(data_dir: str, progress=print) -> dict:
    t0 = time.time()
    store = BarStore(data_dir)
    bars_all = store._read_table("bars")
    cov = sessions.session_coverage(bars_all)
    del bars_all
    days = set(cov[cov >= sessions.MIN_COVERAGE].index)
    end = max(days)
    spy = store.benchmark(START, end, as_of=end)
    spy = spy[spy["date"].isin(days)].reset_index(drop=True)
    targets = {"SPY": spy, "QQQ": _hist(store, "QQQ", end, days),
               "IWM": _hist(store, "IWM", end, days)}
    fwd = {k: ml.index_forward(v) for k, v in targets.items() if not v.empty}
    hyg, ief = _hist(store, "HYG", end, days), _hist(store, "IEF", end, days)
    hyg_ief = None
    if not hyg.empty and not ief.empty:
        hyg_ief = (hyg.set_index("date")["close"] / ief.set_index("date")["close"]).dropna()

    ser = SeriesStore(data_dir).read()
    bpath = os.path.join(data_dir, "macro", "breadth.parquet")
    ipath = os.path.join(data_dir, "macro", "industries.parquet")
    breadth = pd.read_parquet(bpath) if os.path.exists(bpath) else None
    dates = spy["date"].tolist()
    spy_close = spy.set_index("date")["close"]
    raw = ml.macro_inputs(dates, spy_close, breadth, ser, hyg_ief)
    z = raw.apply(ml.zscore)
    regime = ml.spy_regime(spy)
    res = ml.evaluate_inputs(z, fwd, regime)
    comp, selected = ml.composite(z, res)
    labels = ml.label(comp)
    odds = ml.regime_odds(labels, fwd["SPY"])
    comp_x = comp * fwd["SPY"][21].reindex(comp.index)
    tr = (comp.index >= ml.TRAIN[0]) & (comp.index <= ml.TRAIN[1])
    te = comp.index >= ml.TEST_START
    comp_t = {"train": ml._t(comp_x[tr], 21), "test": ml._t(comp_x[te], 21)}
    progress(f"macro inputs scored ({time.time() - t0:.0f}s)")

    ind_res = pd.DataFrame()
    ind_panel = None
    if os.path.exists(ipath):
        ind = pd.read_parquet(ipath)
        factors = ml.factor_changes(ser, sorted(ind["date"].unique()))
        ind_panel = ml.industry_panel(ind, factors)
        full = ml.evaluate_industries(ind_panel, regime).assign(period="full")
        test = ml.evaluate_industries(ind_panel[ind_panel["date"] >= ml.TEST_START],
                                      regime).assign(period="test")
        ind_res = pd.concat([full, test], ignore_index=True)
        progress(f"industries scored ({time.time() - t0:.0f}s)")

    run_date = end
    out_dir = os.path.join(data_dir, "macro", "runs")
    os.makedirs(out_dir, exist_ok=True)
    res.to_parquet(os.path.join(out_dir, f"{run_date}_inputs.parquet"), index=False)
    if not ind_res.empty:
        ind_res.to_parquet(os.path.join(out_dir, f"{run_date}_industries.parquet"), index=False)
    reg = pd.DataFrame({"date": comp.index, "composite": comp.to_numpy(),
                        "regime": labels.to_numpy()}).dropna(subset=["composite"])
    reg.to_parquet(os.path.join(data_dir, "macro", "regime.parquet"), index=False)

    md = render(run_date, raw, res, selected, comp, labels, odds, comp_t, ind_res, ind_panel,
                ser)
    path = os.path.join(out_dir, f"{run_date}.md")
    with open(path, "w") as f:
        f.write(md)
    progress(f"done in {time.time() - t0:.0f}s — {path}")
    return {"inputs": res, "industries": ind_res, "summary": md, "path": path}


def render(run_date, raw, res, selected, comp, labels, odds, comp_t, ind_res, ind_panel,
           ser) -> str:
    L = [f"# Macro & industry lab — {run_date}", "",
         f"Train {ml.TRAIN[0]}..{ml.TRAIN[1]}, test {ml.TEST_START}..{run_date}. "
         "Timing return = orientation × z-score × forward return; t = the signal lab's "
         "Newey-West pass_t. 'Pass' = the signal lab's full bar on 2000-today "
         "(t ≥ 3, ≥ 4/5 periods positive, positive in up and down markets).", ""]
    if not ser.empty:
        src = ser.groupby("series").agg(source=("source", "first"), first=("date", "min"),
                                        last=("date", "max"))
        L += ["## Data", "", "| series | source | from | to |", "|---|---|---|---|"]
        L += [f"| {k} | {r.source} | {r.first} | {r.last} |" for k, r in src.iterrows()]
        L.append("")
    missing = [c for c in raw.columns if raw[c].notna().sum() == 0]
    if missing:
        L += [f"No data (series unavailable): {', '.join(missing)}.", ""]
    L += ["## Macro inputs vs SPY / QQQ / IWM", "",
          "| input | target | h | t train | t test | mean test | pass (full) | why not |",
          "|---|---|---|---|---|---|---|---|"]
    for _, r in res.sort_values(["input", "target", "horizon"]).iterrows():
        L.append(f"| {r.input} | {r.target} | {r.horizon} | {_f(r.t_train)} | {_f(r.t_test)} "
                 f"| {_pct(r.mean_test)} | {'✅' if r.passed_full else '—'} | "
                 f"{'' if r.passed_full else r.reasons} |")
    L += ["", "## Composite regime", "",
          f"Inputs chosen on TRAIN (SPY 21-day t ≥ {ml.COMPOSITE_T}): "
          f"{', '.join(selected) if selected else 'none qualified — all inputs averaged'}.",
          f"Composite timing t (SPY, 21 days): train {_f(comp_t['train'][1])}, "
          f"test {_f(comp_t['test'][1])}.", ""]
    last = comp.dropna()
    if len(last):
        d = last.index[-1]
        L += [f"**Today ({d}): composite {last.iloc[-1]:+.2f} → {labels[d]}.**", ""]
        L += ["Current inputs (z-score, oriented so + is good for stocks):", ""]
        zz = raw.apply(ml.zscore).loc[d]
        L += ["| input | value | oriented z |", "|---|---|---|"]
        for c in raw.columns:
            if pd.notna(zz[c]):
                L.append(f"| {c} | {_f(raw.loc[d, c], 4)} | {ml.MACRO_INPUTS[c][0] * zz[c]:+.2f} |")
        L.append("")
    L += ["Test-period odds that SPY is up, by regime:", "",
          "| horizon | regime | days | P(up) | mean return |", "|---|---|---|---|---|"]
    for _, r in odds.iterrows():
        L.append(f"| {r.horizon} | {r.regime} | {r.n} | {_f(r.p_up * 100, 0)}% | {_pct(r['mean'])} |")
    if not ind_res.empty:
        L += ["", "## Industry rotation (top fifth of industries vs the average industry)", "",
              "| signal | period | bucket | side | t | mean | periods + | up | down | pass |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        sub = ind_res[ind_res["bucket"].isin([4, 5])]
        for _, r in sub.sort_values(["signal", "period", "bucket", "side"]).iterrows():
            L.append(f"| {r.signal} | {r.period} | {r.bucket} | {r.side} | {_f(r.t)} | "
                     f"{_pct(r['mean'])} | {r.positive_periods}/{len(r.periods)} | "
                     f"{_pct(r.up_mean)} | {_pct(r.down_mean)} | {'✅' if r.passed else '—'} |")
        passing = ind_res[(ind_res["period"] == "full") & ind_res["passed"]
                          & (ind_res["side"] == "long")
                          & ind_res["bucket"].isin([4, 5])]["signal"].unique().tolist()
        show = passing or ["ind_mom_6_1"]
        latest = ind_panel["date"].max()
        today = ind_panel[ind_panel["date"] == latest]
        for s in show:
            t = today.dropna(subset=[s]).sort_values(s, ascending=False)
            note = "" if passing else " (no industry signal passed; shown for reference)"
            L += ["", f"Top / bottom industries by {s} on {latest}{note}:", "",
                  "| top | value | bottom | value |", "|---|---|---|---|"]
            top, bot = t.head(8), t.tail(8).iloc[::-1]
            for (_, a), (_, b) in zip(top.iterrows(), bot.iterrows()):
                L.append(f"| {a.ticker} | {a[s]:+.3f} | {b.ticker} | {b[s]:+.3f} |")
    return "\n".join(L) + "\n"


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    out = run(data_dir)
    print()
    print(out["summary"])
    return 0


if __name__ == "__main__":
    sys.exit(main())

# scripts/run_rk_round_two.py
"""RK indices, round two (docs/superpowers/specs/2026-12-24-rk-indices-round-two-design.md).

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_rk_round_two.py [--cache DIR] [--check]

Needs data/rk/share_history.parquet and homes.parquet (scripts/fetch_share_history.py). No API
calls. `--check` runs only the data check (does the pool follow SPY?).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

import numpy as np                                                # noqa: E402
import pandas as pd                                               # noqa: E402

from barstore import sessions                                    # noqa: E402
from barstore.lab.panel import load_adjusted_bars                # noqa: E402
from barstore.rk import index as X                               # noqa: E402
from barstore.rk import pool as P                                # noqa: E402
from barstore.rk import tilt as T                                # noqa: E402
from barstore.rk.scorecard import annual, scorecard              # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402
from run_rk_indices import LOAD_FROM, ROOT, TEST_FROM, TRAIN_FROM, earnings_scores, show  # noqa: E402

FIELDS = ("close", "split_close", "dollar_volume")
MIN_CORRELATION = 0.98


def load(data_dir: str, cache: str | None):
    """(prices, benchmarks, share counts by day, securities) of the domestic candidates."""
    store = BarStore(data_dir)
    secs = store._read_table("securities").drop_duplicates("ticker")
    history = pd.read_parquet(os.path.join(data_dir, "rk", "share_history.parquet"))
    homes = pd.read_parquet(os.path.join(data_dir, "rk", "homes.parquet")).set_index("ticker")
    domestic = homes.index[homes["home"].str.startswith("Domestic")
                           | ((homes["home"] == "") & (homes["country"] == "United States"))]
    today = secs.set_index("ticker")["shares_outstanding"]
    files = {k: os.path.join(cache, f"rk2_{k}.parquet") for k in (*FIELDS, "bench")} if cache else {}
    if files and all(os.path.exists(f) for f in files.values()):
        w = {k: pd.read_parquet(f) for k, f in files.items()}
        bench = w.pop("bench")
    else:
        raw = store._read_table("bars")[["ticker", "date", "close"]]
        raw = raw[raw["date"] >= LOAD_FROM]
        cov = sessions.session_coverage(raw)
        days = sorted(cov[cov >= sessions.MIN_COVERAGE].index)
        c = secs[(secs["type"] == "common") & P.is_common(secs["name"])
                 & secs["ticker"].isin(domestic)]
        most = history.groupby("ticker")["shares"].max().combine(today, max)
        top = raw.groupby("ticker")["close"].max()
        names = [t for t in c["ticker"] if t in top.index and top[t] * most.get(t, 0) >= P.MIN_CAP]
        bars = load_adjusted_bars(store, names, days[0], days[-1], sessions=set(days))
        bars["dollar_volume"] = bars["raw_close"] * bars["volume"]
        w = {k: bars.pivot(index="date", columns="ticker", values=k).astype("float32") for k in FIELDS}
        bench = pd.DataFrame({
            "SPY": store.benchmark(days[0], days[-1], as_of=days[-1]).set_index("date")["close"],
            "OEF": store.history("OEF", days[0], days[-1], as_of=days[-1]).set_index("date")["close"]})
        bench = bench.reindex(w["close"].index)
        for k, f in files.items():
            (bench if k == "bench" else w[k]).to_parquet(f)
    p = P.Prices(*(w[k] for k in FIELDS))
    shares = P.shares_known(history[history["ticker"].isin(p.close.columns)], p.close.index,
                            today.reindex(p.close.columns))
    return p, bench, shares, secs


def prepare(p, shares, secs):
    ret = P.clean_returns(p)
    level, cap = P.levels(p, ret), P.market_cap(p, shares)
    ok = P.eligible(p, shares, P.company_of(secs))
    days = list(p.close.index)
    first = P.month_ends([x for x in days if x < TRAIN_FROM])[-1]
    decide = [d for d in P.month_ends(days) if d >= first and d != days[-1]]
    pools = {}
    for d in decide:
        i = days.index(d)
        names = ok.columns[ok.loc[d]]
        pools[d] = names[level[names].iloc[i - 252].notna().to_numpy()]
    return ret, level, cap, days, pools


def data_check(ret, cap, days, pools, spy) -> dict:
    """The 500 largest pool companies at market weights, against SPY."""
    plan = {}
    for d, names in pools.items():
        c = cap.loc[d, names].nlargest(500)
        plan[days.index(d)] = c / c.sum()
    r = X.index_returns(ret, plan)
    b = spy.reindex(r.index)
    d = pd.concat([r, b], axis=1).dropna()
    return {"correlation": float(d.iloc[:, 0].corr(d.iloc[:, 1])), "annual": annual(d.iloc[:, 0]),
            "spy_annual": annual(d.iloc[:, 1]), "pool_size": {k: len(v) for k, v in pools.items() if k[5:7] == "12"},
            "largest_now": cap.loc[max(pools), pools[max(pools)]].nlargest(12).div(1e9).round(0).to_dict()}


def run(data_dir: str, cache: str | None = None, check_only: bool = False, progress=print) -> dict:
    t0 = time.time()
    p, bench, shares, secs = load(data_dir, cache)
    ret, level, cap, days, pools = prepare(p, shares, secs)
    b = bench.ffill().pct_change(fill_method=None)
    check = data_check(ret, cap, days, pools, b["SPY"])
    progress(f"{p.close.shape[1]} stocks to {days[-1]} ({time.time() - t0:.0f}s). Data check: {check}")
    if check_only:
        return {"check": check}
    if check["correlation"] < MIN_CORRELATION:
        raise SystemExit("the pool does not follow SPY closely enough: fix the data first")
    sector = secs.set_index("ticker")["sector"].replace("", np.nan)
    earn = earnings_scores(data_dir, list(pools), np.asarray(days))
    plans: dict = {(r, n): {} for r in T.RECIPES for n in X.SIZES}
    changes: dict = {k: [] for k in plans}
    for d, names in pools.items():
        i = days.index(d)
        leader = X.scores_at(level, ret, i, names, earn.get(d))["leader"]
        loser = T.loser_score(level, ret, i, names, earn.get(d))
        for (r, n), plan in plans.items():
            held = set(plan[max(plan)].index) if plan else set()
            plan[i] = T.choose(r, leader, loser, cap.loc[d, names], sector, n, held)
            if held:
                changes[(r, n)].append(len(set(plan[i].index) - held))
    series = {k: X.index_returns(ret, v) for k, v in plans.items()}
    progress(f"{len(series)} index histories built ({time.time() - t0:.0f}s)")

    def cards(lo: str, hi: str) -> dict:
        def cut(x):
            return x[(x.index >= lo) & (x.index < hi)]
        return {r.name: {n: scorecard(cut(series[(r, n)]), cut(b["SPY"]), cut(b["OEF"]), cut(series[(r.control, n)]))
                         for n in X.SIZES} for r in T.RECIPES}
    train = cards(TRAIN_FROM, TEST_FROM)
    mean_ir = {r.name: float(np.mean([train[r.name][n]["spy"]["ir"] for n in X.SIZES])) for r in T.RECIPES}
    chosen = max((r for r in T.RECIPES if not r.is_control), key=lambda r: mean_ir[r.name])
    out = {"end": days[-1], "check": check, "chosen": chosen.name, "train_ir": mean_ir, "train": train,
           "test": cards(TEST_FROM, "9999"),
           "changes_per_month": {n: float(np.mean(changes[(chosen, n)])) for n in X.SIZES},
           "members": {n: plans[(chosen, n)][max(plans[(chosen, n)])].sort_values(ascending=False).round(5).to_dict()
                       for n in X.SIZES}}
    daily = pd.DataFrame({f"RK{n}": series[(chosen, n)] for n in X.SIZES}
                         | {f"TOP{n}": series[(chosen.control, n)] for n in X.SIZES})
    daily[["SPY", "OEF"]] = b[["SPY", "OEF"]].reindex(daily.index)
    folder = os.path.join(data_dir, "rk")
    daily.to_parquet(os.path.join(folder, f"{out['end']}_round_two_daily.parquet"))
    with open(os.path.join(folder, f"{out['end']}_round_two.json"), "w") as f:
        json.dump(out, f, indent=1)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    r = run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")), a.cache, a.check,
            progress=lambda m: print(m, flush=True))
    if a.check:
        return 0
    print("train IR vs SPY, mean of the five sizes:", {k: round(v, 2) for k, v in r["train_ir"].items()})
    print("chosen:", r["chosen"], " ('pool' below = the same number of largest companies, no picking)")
    show("TRAIN 2008-2017, chosen", {r["chosen"]: r["train"][r["chosen"]]})
    show("TEST 2018-now, chosen", {r["chosen"]: r["test"][r["chosen"]]})
    show("TEST, all recipes (context only)", r["test"])
    print("names changed per month:", {k: round(v, 1) for k, v in r["changes_per_month"].items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())

# scripts/run_rk_indices.py
"""Research for the RK indices (docs/superpowers/specs/2026-12-24-rk-indices-design.md).

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_rk_indices.py [--cache DIR] [--train-only]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import numpy as np                                                # noqa: E402
import pandas as pd                                               # noqa: E402

from barstore import sessions                                    # noqa: E402
from barstore.lab.event_signals import EARNINGS_CARRY_DAYS, earnings_history, load_event_tables  # noqa: E402
from barstore.lab.panel import load_adjusted_bars                # noqa: E402
from barstore.rk import index as X                               # noqa: E402
from barstore.rk import pool as P                                # noqa: E402
from barstore.rk.scorecard import scorecard                      # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOAD_FROM, TRAIN_FROM, TEST_FROM = "2006-01-01", "2008-01-01", "2018-01-01"


def load(data_dir: str, cache: str | None = None) -> tuple[P.Prices, pd.DataFrame, pd.DataFrame]:
    """(prices of every stock that could reach the pool, SPY and OEF closes, securities)."""
    store = BarStore(data_dir)
    secs = store._read_table("securities").drop_duplicates("ticker")
    files = {k: os.path.join(cache, f"rk_{k}.parquet") for k in ("close", "split_close", "dollar_volume", "bench")} \
        if cache else {}
    if files and all(os.path.exists(f) for f in files.values()):
        t = {k: pd.read_parquet(f) for k, f in files.items()}
        return P.Prices(t["close"], t["split_close"], t["dollar_volume"]), t["bench"], secs
    raw = store._read_table("bars")[["ticker", "date", "close"]]
    raw = raw[raw["date"] >= LOAD_FROM]
    cov = sessions.session_coverage(raw)
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index)
    c = secs[(secs["type"] == "common") & (secs["shares_outstanding"] > 0) & P.is_common(secs["name"])]
    top = raw.groupby("ticker")["close"].max()
    shares = c.set_index("ticker")["shares_outstanding"]
    names = [t for t in c["ticker"] if t in top.index and top[t] * shares[t] >= P.MIN_CAP]
    bars = load_adjusted_bars(store, names, days[0], days[-1], sessions=set(days))
    bars["dollar_volume"] = bars["raw_close"] * bars["volume"]
    w = {k: bars.pivot(index="date", columns="ticker", values=k).astype("float32")
         for k in ("close", "split_close", "dollar_volume")}
    bench = pd.DataFrame({"SPY": store.benchmark(days[0], days[-1], as_of=days[-1]).set_index("date")["close"],
                          "OEF": store.history("OEF", days[0], days[-1], as_of=days[-1]).set_index("date")["close"]})
    bench = bench.reindex(w["close"].index)
    if files:
        for k, f in files.items():
            (bench if k == "bench" else w[k]).to_parquet(f)
    return P.Prices(w["close"], w["split_close"], w["dollar_volume"]), bench, secs


def earnings_scores(data_dir: str, dates: list[str], all_days: np.ndarray) -> dict[str, pd.Series]:
    """Per rebalance date: mean rank of sue_yoy and beat_streak from the latest report known then."""
    events = load_event_tables(data_dir)
    if events is None:
        return {}
    h = earnings_history(events.earnings, all_days)[["ticker", "avail", "sue_yoy", "beat_streak"]].sort_values("avail")
    out = {}
    for d in dates:
        old = (pd.Timestamp(d) - pd.Timedelta(days=EARNINGS_CARRY_DAYS)).strftime("%Y-%m-%d")
        x = h[(h["avail"] <= d) & (h["avail"] >= old)].groupby("ticker").tail(1).set_index("ticker")
        out[d] = x[["sue_yoy", "beat_streak"]].rank(pct=True).mean(axis=1)
    return out


def build(p: P.Prices, secs: pd.DataFrame, data_dir: str, recipes=X.RECIPES, sizes=X.SIZES,
          start: str = TRAIN_FROM, end: str | None = None):
    """{(recipe name, size): daily returns}, {weighting: pool returns}, last weights, changes."""
    shares = secs.set_index("ticker")["shares_outstanding"]
    sector = secs.set_index("ticker")["sector"].replace("", np.nan)
    ret = P.clean_returns(p)
    level = P.levels(p, ret)
    ok, cap = P.eligible(p, shares, P.company_of(secs)), P.market_cap(p, shares)
    days = list(p.close.index)
    decide = [d for d in P.month_ends(days) if d >= P.month_ends([x for x in days if x < start])[-1]
              and d != days[-1] and (end is None or d < end)]
    earn = earnings_scores(data_dir, decide, np.asarray(days))
    plans: dict = {(r.name, n): {} for r in recipes for n in sizes}
    pools: dict = {w: {} for w in X.WEIGHTINGS}
    changes: dict = {k: [] for k in plans}
    for d in decide:
        i = days.index(d)
        names = ok.columns[ok.loc[d]]
        names = names[level[names].iloc[i - 252].notna().to_numpy()]
        s, c = X.scores_at(level, ret, i, names, earn.get(d)), cap.loc[d, names]
        for w in X.WEIGHTINGS:
            pools[w][i] = X.pool_weights(X.Recipe("momentum", w, False), c)
        for r in recipes:
            for n in sizes:
                plan = plans[(r.name, n)]
                held = set(plan[max(plan)].index) if plan else set()
                plan[i] = X.choose(r, s[r.score], c, sector, n, held)
                if held:
                    changes[(r.name, n)].append(len(set(plan[i].index) - held))
    series = {k: X.index_returns(ret, v) for k, v in plans.items()}
    return series, {w: X.index_returns(ret, v) for w, v in pools.items()}, \
        {k: v[max(v)] for k, v in plans.items()}, {k: float(np.mean(v)) for k, v in changes.items()}


def run(data_dir: str, cache: str | None = None, train_only: bool = False, progress=print) -> dict:
    t0 = time.time()
    p, bench, secs = load(data_dir, cache)
    progress(f"prices for {p.close.shape[1]} stocks, {p.close.index[0]}..{p.close.index[-1]} ({time.time() - t0:.0f}s)")
    series, pools, last, changes = build(p, secs, data_dir, end=TEST_FROM if train_only else None)
    b = bench.ffill().pct_change(fill_method=None)
    progress(f"{len(series)} index histories built ({time.time() - t0:.0f}s)")

    def cards(lo: str, hi: str) -> dict:
        def cut(x):
            return x[(x.index >= lo) & (x.index < hi)]
        return {r.name: {n: scorecard(cut(series[(r.name, n)]), cut(b["SPY"]), cut(b["OEF"]), cut(pools[r.weighting]))
                         for n in X.SIZES} for r in X.RECIPES}
    train = cards(TRAIN_FROM, TEST_FROM)
    mean_ir = {k: float(np.mean([v[n]["spy"]["ir"] for n in X.SIZES])) for k, v in train.items()}
    chosen = max(mean_ir, key=mean_ir.get)
    out = {"end": p.close.index[-1], "chosen": chosen, "train_ir": mean_ir, "train": train}
    if not train_only:
        out["test"] = cards(TEST_FROM, "9999")
        out["changes_per_month"] = {n: changes[(chosen, n)] for n in X.SIZES}
        out["members"] = {n: last[(chosen, n)].sort_values(ascending=False).round(5).to_dict() for n in X.SIZES}
        daily = pd.DataFrame({f"RK{n}": series[(chosen, n)] for n in X.SIZES})
        daily["POOL"] = pools[chosen.split("/")[1]]
        daily[["SPY", "OEF"]] = b[["SPY", "OEF"]].reindex(daily.index)
        folder = os.path.join(data_dir, "rk")
        os.makedirs(folder, exist_ok=True)
        daily.to_parquet(os.path.join(folder, f"{out['end']}_research_daily.parquet"))
        with open(os.path.join(folder, f"{out['end']}_research.json"), "w") as f:
            json.dump(out, f, indent=1)
    return out


def show(title: str, cards: dict) -> None:
    print(title)
    for name, c in cards.items():
        for n, x in c.items():
            s = x["spy"]
            print(f"  {name:32s} RK{n:<4} {x['annual']:6.1%}/yr (SPY {x['spy_annual']:.1%}) fall {x['drawdown']:.0%}/{x['spy_drawdown']:.0%} "
                  f"| beat SPY: D {s['days_beat']:.1%} W {s['weeks_beat']:.0%} M {s['months_beat']:.0%} Q {s['quarters_beat']:.0%} "
                  f"Y {s['years_beat']:.0%} IR {s['ir']:.2f} worst yr {s['worst_year']:+.0%} | OEF IR {x['oef']['ir']:.2f} "
                  f"| pool {x['pool']['excess']:+.1%} t {x['pool']['t']:.2f} | {'PASS' if x['passed'] else 'fails ' + ','.join(x['fails'])}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache")
    ap.add_argument("--train-only", action="store_true")
    a = ap.parse_args()
    r = run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")), a.cache, a.train_only,
            progress=lambda m: print(m, flush=True))
    print("train IR vs SPY, mean of the five sizes:", {k: round(v, 2) for k, v in r["train_ir"].items()})
    print("chosen:", r["chosen"])
    show("TRAIN 2008-2017, chosen", {r["chosen"]: r["train"][r["chosen"]]})
    if "test" in r:
        show("TEST 2018-now, chosen", {r["chosen"]: r["test"][r["chosen"]]})
        show("TEST, all recipes (context only)", r["test"])
        print("names changed per month:", {k: round(v, 1) for k, v in r["changes_per_month"].items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())

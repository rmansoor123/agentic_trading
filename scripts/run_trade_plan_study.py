# scripts/run_trade_plan_study.py
"""Whole trades, entry to exit, buys and shorts: spec docs/superpowers/specs/2026-12-25-trade-plans-design.md

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_trade_plan_study.py [--from 2014-01-01 --to 2026-12-31]

Writes data/lab/runs/<last session>_trade_plans[_<from>].json."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from barstore import sessions                                     # noqa: E402
from barstore.lab import bad_prices as B, fast_bars, trade_plans as P   # noqa: E402
from barstore.lab.panel import load_benchmark, market_regime      # noqa: E402
from barstore.lab.verdict import judge                            # noqa: E402
from barstore.store.barstore import BarStore                      # noqa: E402

DATA = os.environ.get("BARSTORE_DATA_DIR", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"))


def load(start: str, end: str) -> tuple[dict, pd.DataFrame]:
    b = pd.read_parquet(os.path.join(DATA, "bars.parquet"), columns=["ticker", "date", "close", "volume"], filters=[("date", ">=", start), ("date", "<=", end)])
    cov = sessions.session_coverage(b)
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index.astype(str))
    top = (b["close"] * b["volume"]).groupby(b["ticker"]).quantile(0.98)
    sec = pd.read_parquet(os.path.join(DATA, "securities.parquet"), columns=["ticker", "type"])
    t = set(top.index[top >= 0.75 * P.MIN_DOLLARS]) & set(sec.loc[sec["type"] == "common", "ticker"])
    del b
    spy = load_benchmark(BarStore(DATA), days[0], days[-1], sessions=set(days)).drop_duplicates("date").set_index("date").reindex(days)
    return fast_bars.tables(DATA, t, days[0], days[-1], days), spy


def gates(w: dict, spy: pd.DataFrame) -> dict[int, pd.DataFrame]:
    """{side: dates x tickers bool}: the market and the stock's industry both point the trade's way."""
    from barstore.macro import correlation as X, industry as I
    ind = pd.read_parquet(os.path.join(DATA, "macro", "industries.parquet"), columns=["level", "group", "date", "n", "index_ew"], filters=[("date", ">=", str(int(spy.index[0][:4]) - 1))])
    rank = I.momentum(X.levels(ind)).rank(axis=1, pct=True).reindex(spy.index)
    sec = pd.read_parquet(os.path.join(DATA, "securities.parquet"), columns=["ticker", "industry"]).drop_duplicates("ticker").set_index("ticker")["industry"]
    cols = w["close"].columns
    mine = rank.reindex(columns=sec.reindex(cols)).set_axis(cols, axis=1)
    up = spy["close"] / spy["close"].rolling(200, min_periods=200).mean() - 1
    return {1: (mine > I.TOP) & (up > 0).to_numpy()[:, None], -1: (mine <= I.BOTTOM) & (up < 0).to_numpy()[:, None]}


def drop_bad(x: pd.DataFrame, w: dict, acts: dict) -> pd.DataFrame:
    O, C, V = (w[k].to_numpy() for k in ("open", "close", "volume"))
    days, names = w["close"].index.to_numpy(), w["close"].columns
    with np.errstate(all="ignore"):
        gap = O[1:] / C[:-1]
        jump = np.vstack([np.zeros(C.shape[1], bool), (gap >= B.GAP) | (gap <= 1 / B.GAP)]).cumsum(axis=0)
    t, j, k = (x[c].to_numpy() for c in ("t", "j", "k"))
    look = jump[t + k, j] > jump[t, j]
    bad = np.zeros(len(x), bool)
    for n in np.flatnonzero(look):
        s = slice(t[n], t[n] + k[n] + 1)
        bad[n] = B.why_bad(days[s], O[s, j[n]], C[s, j[n]], V[s, j[n]], acts.get(names[j[n]], [])) is not None
    return x[~bad]


def result(x: pd.DataFrame, side: int, h: int, spy: pd.DataFrame, avg: np.ndarray, regime: pd.Series, gated: bool = False) -> dict:
    days = spy.index.to_numpy()
    t, k = x["t"].to_numpy(), x["k"].to_numpy()
    vs_spy = x["ret"].to_numpy() - side * (spy["close"].to_numpy()[t + k] / spy["open"].to_numpy()[t + 1] - 1)
    vs_avg = np.clip(x["ret"].to_numpy(), -1, 1) - side * avg[t, k]     # one squeeze must not decide a t
    d = pd.Series(vs_avg, index=days[t])
    day = d.groupby(level=0).mean().sort_index()
    v = judge(day, h, regime)
    mid = day.index[len(day) // 2]
    halves = [float(d[d.index < mid].mean()), float(d[d.index >= mid].mean())]
    out = {"n": len(x), "days": len(day), "ret": float(x["ret"].mean()), "vs_spy": float(vs_spy.mean()), "vs_average": float(d.mean()), "win": float((x["ret"] > 0).mean()),
           "median": float(x["ret"].median()), "worst": float(x["ret"].min()), "held": float(x["k"].mean()), "t": float(v.t), "periods": v.positive_periods, "up": float(v.up_mean), "down": float(v.down_mean), "halves": halves,
           "in_r": float((x["ret"] / x["risk"]).mean()) if x["risk"].notna().any() else None, "ends": x["how"].value_counts(normalize=True).round(3).to_dict()}
    return {**out, "passed": bool((v.t >= 3 and v.positive_periods >= 4 if gated else v.passed) and min(halves) > 0 and out["ret"] > 0 and out["vs_spy"] > 0)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", default="2014-01-01")
    ap.add_argument("--to", dest="end", default="2026-12-31")
    ap.add_argument("--gated", action="store_true", help="only with the market and the industry")
    a = ap.parse_args()
    t0 = time.time()
    w, spy = load(f"{int(a.start[:4]) - 1}-01-01", a.end)
    ok = P.eligible(w)
    ok &= (ok.index >= a.start)[:, None]
    print(f"{w['close'].shape} in {time.time() - t0:.0f}s, {ok.sum(axis=1)[ok.any(axis=1)].median():.0f} stocks a day", flush=True)
    regime = market_regime(spy.reset_index())
    avg, atr, sig = P.average_paths(w, ok, 63), P.atr(w), P.signals(w, ok)
    acts = B.split_dates(pd.read_parquet(os.path.join(DATA, "corporate_actions.parquet")))
    print(f"ready {time.time() - t0:.0f}s", flush=True)
    if a.gated:
        g = gates(w, spy)
        sig = {k: s & g[k[1]] for k, s in sig.items()}
    out = {"from": a.start, "end": str(ok.index[-1]), "tests": {}}
    for (name, side), s in sig.items():
        for plan, p in P.PLANS.items():
            x = drop_bad(P.simulate(w, s, atr, side, **p), w, acts)
            r = out["tests"][f"{'buy' if side > 0 else 'short'}/{name}/{plan}"] = result(x, side, p["days"], spy, avg, regime, a.gated)
            print(f"{'buy' if side > 0 else 'short':5s} {name:11s} {plan:5s} n{r['n']:7,d} ret {r['ret']:+.2%} spy {r['vs_spy']:+.2%} avg {r['vs_average']:+.2%} win {r['win']:.0%} med {r['median']:+.2%} t {r['t']:+.1f} {r['periods']}/5 "
                  f"up {r['up']:+.2%} dn {r['down']:+.2%} held {r['held']:.0f} worst {r['worst']:+.0%} {'PASS' if r['passed'] else ''}", flush=True)
    tail = ("_gated" if a.gated else "") + ("" if a.start == "2014-01-01" else f"_{a.start[:4]}")
    with open(os.path.join(DATA, "lab", "runs", f"{out['end']}_trade_plans{tail}.json"), "w") as f:
        json.dump(out, f, indent=1)
    print(f"done {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())

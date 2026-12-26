# scripts/run_trending_news_study.py
"""Do trending stocks with solid news keep going? Spec docs/superpowers/specs/2026-12-25-trending-news-design.md

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_trending_news_study.py --cache DIR [--fetch N]

--cache keeps the price tables between runs. --fetch adds headlines for up to N more moves to
data/lab/move_headlines.parquet (5 API calls each). Writes data/lab/runs/<last session>_trending_news.json.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

from barstore import sessions                                     # noqa: E402
from barstore.lab import bad_prices as B                          # noqa: E402
from barstore.lab.panel import load_adjusted_bars, load_benchmark, market_regime  # noqa: E402
from barstore.lab.verdict import judge                            # noqa: E402
from barstore.movers import earnings_sessions                     # noqa: E402
from barstore.news_reason import reason                           # noqa: E402
from barstore.store.barstore import BarStore                      # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
HOLDS, SEED, MIN_DOLLARS = (5, 21, 63), 7, 20e6
SOLID_UP = {"deal", "drug", "analyst", "management"}
SOLID_DOWN = SOLID_UP | {"share_sale", "legal_short"}
FIELDS = ("open", "close", "raw_close", "volume")


def _part(a):
    return load_adjusted_bars(BarStore(DATA), *a)


def tables(cache: str) -> dict[str, pd.DataFrame]:
    if not all(os.path.exists(f"{cache}/tn_{k}.parquet") for k in (*FIELDS, "spy")):
        b = pd.read_parquet(os.path.join(DATA, "bars.parquet"), columns=["ticker", "date", "close", "volume"], filters=[("date", ">=", "2013-01-01")])
        cov = sessions.session_coverage(b)
        days = sorted(cov[cov >= sessions.MIN_COVERAGE].index.astype(str))
        top = (b["close"] * b["volume"]).groupby(b["ticker"]).quantile(0.98)
        sec = pd.read_parquet(os.path.join(DATA, "securities.parquet"))
        t = sorted(set(top.index[top >= 0.75 * MIN_DOLLARS]) & set(sec.loc[sec["type"] == "common", "ticker"]))
        with ProcessPoolExecutor(5) as ex:
            bars = pd.concat(ex.map(_part, [(t[i::16], days[0], days[-1]) for i in range(16)]), ignore_index=True)
        for k in FIELDS:
            bars.pivot(index="date", columns="ticker", values=k).reindex(days).astype("float64").to_parquet(f"{cache}/tn_{k}.parquet")
        load_benchmark(BarStore(DATA), days[0], days[-1], sessions=set(days)).to_parquet(f"{cache}/tn_spy.parquet")
    return {k: pd.read_parquet(f"{cache}/tn_{k}.parquet") for k in (*FIELDS, "spy")}


def moves(w: dict, start: str = "2014-01-01") -> pd.DataFrame:
    """Every 5%+ move of an eligible stock, its trend the day before and what followed."""
    c, o, raw = w["close"], w["open"], w["raw_close"]
    ok = (raw.shift(1) >= 5) & ((raw * w["volume"]).rolling(20, min_periods=20).mean().shift(1) >= MIN_DOLLARS)
    ret = c / c.shift(1) - 1
    ok &= ret.notna() & (c.index >= start)[:, None]
    gap, half = c / c.rolling(200, min_periods=200).mean() - 1, c / c.shift(126) - 1
    trend = (((gap > 0) & (half > 0)).astype(int) - ((gap < 0) & (half < 0)).astype(int)).shift(1)
    spy = w["spy"].drop_duplicates("date").set_index("date")
    m = ret.where(ok & (ret.abs() >= 0.05)).stack().dropna().rename("ret").to_frame()
    m["trend"] = trend.stack().reindex(m.index)
    for h in HOLDS:
        raw_f = c.shift(-h) / o.shift(-1) - 1
        f = raw_f.where(ok)
        f = f.clip(f.quantile(0.01, axis=1), f.quantile(0.99, axis=1), axis=0)
        m[f"x_{h}"] = f.sub(f.mean(axis=1), axis=0).stack().reindex(m.index)
        m[f"s_{h}"] = raw_f.sub((spy["close"].shift(-h) / spy["open"].shift(-1) - 1).reindex(c.index), axis=0).stack().reindex(m.index)
    return m.rename_axis(["date", "ticker"]).reset_index()


def drop_bad(m: pd.DataFrame, w: dict) -> pd.DataFrame:
    """Blank every hold whose window contains a price that cannot be believed."""
    acts = B.split_dates(pd.read_parquet(os.path.join(DATA, "corporate_actions.parquet")))
    o, c, v = (w[k] for k in ("open", "close", "volume"))
    days, at, col = c.index.to_numpy(), {d: i for i, d in enumerate(c.index)}, {t: i for i, t in enumerate(c.columns)}
    O, C, V = o.to_numpy(), c.to_numpy(), v.to_numpy()
    n = 0
    bad = {h: np.zeros(len(m), bool) for h in HOLDS}
    for k, (d, t) in enumerate(zip(m["date"], m["ticker"])):
        i, j = at[d], col[t]
        for h in HOLDS:
            s = slice(i, i + h + 1)
            g = O[s, j][1:] / C[s, j][:-1]
            if len(g) and np.nanmax(np.maximum(g, 1 / g), initial=1) >= B.GAP and B.why_bad(days[s], O[s, j], C[s, j], V[s, j], acts.get(t, [])):
                bad[h][k] = True
                n += 1
    for h in HOLDS:
        m.loc[bad[h], [f"x_{h}", f"s_{h}"]] = np.nan
    print(f"{n} holds dropped for bad prices", flush=True)
    return m


def surprise(days: list[str]) -> dict:
    """(ticker, session) -> +1 beat, -1 miss, 0 in line or no estimate."""
    e = pd.read_parquet(os.path.join(DATA, "earnings.parquet"))
    out = {}
    for sign, g in ((1, e[e["actual"] > e["estimate"]]), (-1, e[e["actual"] < e["estimate"]]), (0, e[~(e["actual"] != e["estimate"]) | e["estimate"].isna()])):
        for k in earnings_sessions(g, days):
            out[k] = sign if out.get(k, sign) == sign else 0
    return out


def result(g: pd.DataFrame, side: int, h: int, regime: pd.Series) -> dict:
    x = g.dropna(subset=[f"x_{h}", f"s_{h}"])
    out = {"n": int(len(x))}
    if not len(x):
        return {**out, "verdict": "too few"}
    a, s = side * x[f"x_{h}"], side * x[f"s_{h}"]
    out |= {"vs_average": float(a.mean()), "vs_spy": float(s.mean()), "median_vs_spy": float(s.median()), "win": float((s > 0).mean())}
    if len(x) < 100:
        return {**out, "verdict": "too few"}
    day = a.groupby(x["date"]).mean().sort_index()
    v = judge(day, h, regime)
    mid = day.index[len(day) // 2]
    halves = [float(a[x["date"] < mid].mean()), float(a[x["date"] >= mid].mean())]
    passed = v.passed and min(halves) > 0 and out["vs_spy"] > 0
    return {**out, "t": float(v.t), "days": len(day), "periods": v.positive_periods, "up": float(v.up_mean), "down": float(v.down_mean), "halves": halves,
            "verdict": "pass" if passed else "no"}


def fetch(m: pd.DataFrame, days: list[str], limit: int) -> None:
    from run_overreaction_study import fetch as get
    from barstore.adapters.eodhd import EODHDAdapter
    path = os.path.join(DATA, "lab", "move_headlines.parquet")
    have = pd.read_parquet(path, columns=["ticker", "date"])
    have = set(zip(have["ticker"], have["date"]))
    todo = m[(m["ret"].abs() >= 0.10) & (m["date"] >= "2021-01-01") & (m["date"] <= days[-6]) & ~m["reported"]]
    todo = todo[[k not in have for k in zip(todo["ticker"], todo["date"])]]
    print(f"{len(todo):,} moves without headlines", flush=True)
    todo = todo.sample(min(limit, len(todo)), random_state=SEED)
    before, a = dict(zip(days[1:], days[:-1])), EODHDAdapter(os.environ["EODHD_API_TOKEN"])
    for i in range(0, len(todo), 1000):                # saved every 1,000, so a stop loses little
        get(todo.iloc[i:i + 1000], {}, before, a, path)
        print(f"headlines {min(i + 1000, len(todo)):,}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", required=True)
    ap.add_argument("--fetch", type=int, default=0)
    a = ap.parse_args()
    t0 = time.time()
    w = tables(a.cache)
    days = list(w["close"].index)
    m = moves(w)
    eps = surprise(days)
    m["reported"] = [k in eps for k in zip(m["ticker"], m["date"])]
    print(f"{len(m):,} moves ({time.time() - t0:.0f}s)", flush=True)
    if a.fetch:
        fetch(m, days, a.fetch)
        return 0
    m = drop_bad(m, w)
    m["eps"] = [eps.get(k, 0) for k in zip(m["ticker"], m["date"])]
    heads = pd.read_parquet(os.path.join(DATA, "lab", "move_headlines.parquet"))
    names = pd.read_parquet(os.path.join(DATA, "securities.parquet")).drop_duplicates("ticker").set_index("ticker")["name"].fillna("").to_dict()
    before = dict(zip(days[1:], days[:-1]))
    n = m[(m["ret"].abs() >= 0.10) & ~m["reported"]].merge(heads, on=["ticker", "date"])
    n["why"] = [reason([{"date": x[0], "title": x[1]} for x in json.loads(t) if str(x[0]) >= f"{before[d]}T20:00"], k, names.get(k, ""), False)[0]
                for k, d, t in zip(n["ticker"], n["date"], n["titles"])]
    e = m[m["reported"]]
    up, dn = e[e["ret"] > 0], e[e["ret"] < 0]
    nu, nd = n[n["ret"] > 0], n[n["ret"] < 0]
    tests = {"A1 buy: beat, jump, uptrend": (up[(up["eps"] == 1) & (up["trend"] == 1)], 1), "A2 short: miss, drop, downtrend": (dn[(dn["eps"] == -1) & (dn["trend"] == -1)], -1),
             "B1 buy: solid news, jump, uptrend": (nu[nu["why"].isin(SOLID_UP) & (nu["trend"] == 1)], 1),
             "B2 short: solid news, drop, downtrend": (nd[nd["why"].isin(SOLID_DOWN) & (nd["trend"] == -1)], -1),
             "B3 short: jump, no story": (nu[nu["why"] == "none"], -1), "B4 short: drop, no story": (nd[nd["why"] == "none"], -1)}
    context = {"beat, jump, downtrend": (up[(up["eps"] == 1) & (up["trend"] == -1)], 1), "miss, jump, uptrend": (up[(up["eps"] == -1) & (up["trend"] == 1)], 1),
               "miss, drop, uptrend": (dn[(dn["eps"] == -1) & (dn["trend"] == 1)], -1), "beat, drop, downtrend": (dn[(dn["eps"] == 1) & (dn["trend"] == -1)], -1),
               "solid news, jump, any trend": (nu[nu["why"].isin(SOLID_UP)], 1), "solid news, drop, any trend": (nd[nd["why"].isin(SOLID_DOWN)], -1),
               **{f"{s} on {k}": (g[g["why"] == k], 1 if s == "jump" else -1) for s, g in (("jump", nu), ("drop", nd)) for k in sorted(set(n["why"]) - {"none"})}}
    regime = market_regime(w["spy"])
    out = {"end": days[-1], "headlines": int(len(n)), "tests": {}, "context": {}}
    for part, group in (("tests", tests), ("context", context)):
        for k, (g, side) in group.items():
            r = out[part][k] = {str(h): result(g, side, h, regime) for h in HOLDS}
            print(f"{k:38s} " + " | ".join(f"{h}d n{x['n']:5d} avg {x.get('vs_average', 0):+.2%} spy {x.get('vs_spy', 0):+.2%} med {x.get('median_vs_spy', 0):+.2%} win {x.get('win', 0):.0%} t {x.get('t', 0):+.1f} {x.get('periods', '-')}/5 {x['verdict']}" for h, x in r.items()))
    with open(os.path.join(DATA, "lab", "runs", f"{days[-1]}_trending_news.json"), "w") as f:
        json.dump(out, f, indent=1)
    print(f"done ({time.time() - t0:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

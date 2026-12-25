# scripts/run_overreaction_study.py
"""Overreaction study (docs/superpowers/specs/2026-12-25-overreaction-design.md).
Part B spends about 5 x --sample API calls once; headlines are kept in data/lab/move_headlines.parquet.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_overreaction_study.py [--sample 6500]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import numpy as np                                                # noqa: E402
import pandas as pd                                               # noqa: E402

from barstore.lab import bad_prices as B                         # noqa: E402
from barstore import sessions                                    # noqa: E402
from barstore.adapters.eodhd import EODHDAdapter                 # noqa: E402
from barstore.lab.panel import load_adjusted_bars, load_benchmark, market_regime  # noqa: E402
from barstore.lab.verdict import judge                           # noqa: E402
from barstore.movers import earnings_sessions                    # noqa: E402
from barstore.news_reason import reason                          # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOLDS, SEED = (1, 5, 21), 7


def moves(w: dict, days: list[str], start: str, splits: dict) -> pd.DataFrame:
    """Every eligible 5%+ move with its later returns less the average eligible stock. The moves count
    as traded: trimming them hides the squeezes that a short pays for. Only the average is trimmed.
    A return on prices a misdated split or an untraded bar made up is left empty."""
    dv = (w["raw_close"] * w["volume"]).rolling(20, min_periods=20).mean()
    ok = (w["raw_close"].shift(1) >= 5) & (dv.shift(1) >= 5e6)
    ret = w["close"] / w["close"].shift(1) - 1
    ok &= ret.notna() & (w["raw_close"].index.to_numpy() >= start)[:, None]
    i, j = np.nonzero((ok & (ret.abs() >= 0.05)).to_numpy())
    D, T = np.array(days), w["close"].columns.to_numpy()
    out = pd.DataFrame({"date": D[i], "ticker": T[j], "ret": ret.to_numpy()[i, j], "dollar_volume": dv.shift(1).to_numpy()[i, j]})
    O, C, V = (w[k].to_numpy(dtype=float) for k in ("open", "close", "volume"))
    with np.errstate(all="ignore"):                              # only a stock with such a gap needs the slow look
        gap = np.abs(np.log(O[1:] / C[:-1])) >= np.log(B.GAP)
    count = np.vstack([np.zeros((1, len(T))), np.zeros((1, len(T))), np.cumsum(gap, axis=0)])   # gaps before row k
    for h in HOLDS:
        f = w["close"].shift(-h) / w["open"].shift(-1) - 1
        e = f.where(ok)
        x = f.to_numpy()[i, j] - e.clip(e.quantile(0.01, axis=1), e.quantile(0.99, axis=1), axis=0).mean(axis=1).to_numpy()[i]
        end = np.minimum(i + h, len(D) - 1)
        for k in np.flatnonzero(count[end + 1, j] - count[i, j] > 0):
            s = slice(max(i[k] - 1, 0), end[k] + 1)
            have = ~np.isnan(O[s, j[k]]) & ~np.isnan(C[s, j[k]])
            if B.why_bad(D[s][have], O[s, j[k]][have], C[s, j[k]][have], V[s, j[k]][have], splits.get(T[j[k]], [])):
                x[k] = np.nan
        out[f"x_{h}"] = x
    return out


def fetch(sample: pd.DataFrame, names: dict, before: dict, adapter, path: str) -> pd.DataFrame:
    done = pd.read_parquet(path) if os.path.exists(path) else pd.DataFrame(columns=["ticker", "date", "titles"])
    have = set(zip(done["ticker"], done["date"]))
    todo = [(t, d) for t, d in zip(sample["ticker"], sample["date"]) if (t, d) not in have]

    def one(k):
        t, d = k
        for wait in (1, 5, None):
            try:
                x = adapter._json("news", s=f"{t.replace('.', '-')}.US", limit=100, **{"from": before[d], "to": d}) or []
                return {"ticker": t, "date": d, "titles": json.dumps([[a.get("date"), a.get("title")] for a in x if a.get("title")])}
            except Exception as e:                       # noqa: BLE001
                if wait is None:
                    print(f"failed {t} {d}: {type(e).__name__}")
                    return None
                time.sleep(wait)
    new = []
    with ThreadPoolExecutor(4) as ex:
        for r in ex.map(one, todo):
            if r:
                new.append(r)
    print(f"{len(todo)} headlines were missing")
    done = pd.concat([done, pd.DataFrame(new)], ignore_index=True) if new else done
    if new:
        done.to_parquet(path + ".tmp", index=False)
        os.replace(path + ".tmp", path)
    return done


def result(g: pd.DataFrame, h: int, regime: pd.Series) -> dict:
    x = g.dropna(subset=[f"x_{h}"])
    fade = -np.sign(x["ret"]) * x[f"x_{h}"]
    out = {"n": int(len(x)), "fade": float(fade.mean()) if len(x) else None, "win": float((fade > 0).mean()) if len(x) else None}
    if len(x) < 100:
        return {**out, "verdict": "too few"}
    day = fade.groupby(x["date"]).mean().sort_index()
    side = 1 if day.mean() >= 0 else -1
    v = judge(side * day, h, regime)
    halves = [float(fade[(x["date"] >= a) & (x["date"] < b)].mean()) for a, b in (("2021", "2024"), ("2024", "2027"))]
    steady = halves[0] * halves[1] > 0
    return {**out, "trade": "fade" if side > 0 else "follow", "day_mean": float(day.mean()), "t": float(v.t), "days": int(len(day)),
            "periods": v.positive_periods, "up": float(v.up_mean * side), "down": float(v.down_mean * side), "halves": halves,
            "verdict": "pass" if v.passed and steady else "suggestive" if v.t >= 2 and steady else "no evidence"}


def show(name, r):
    print(f"{name:34s} " + " | ".join(f"{h:>2}d n{x['n']:6d} fade {x['fade'] or 0:+.2%} t {x.get('t', 0):.1f} {x.get('trade', '')[:6]:6s} {x['verdict'][:10]:10s}" for h, x in r.items()))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=6500)
    ap.add_argument("--out", help="folder for the results; default data/lab/runs, which the News movers page reads")
    a = ap.parse_args()
    t0 = time.time()
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    store = BarStore(data_dir)
    secs = store._read_table("securities").drop_duplicates("ticker").set_index("ticker")
    cache = os.environ.get("STUDY_CACHE")                     # prices prepared by run_bounce_study.py
    if cache and os.path.exists(cache):
        days, bench, w = pd.read_pickle(cache)
    else:
        raw = store._read_table("bars")
        cov = sessions.session_coverage(raw[raw["date"] >= "2012-10-01"])
        del raw
        days = sorted(cov[cov >= sessions.MIN_COVERAGE].index)
        tickers = sorted(set(store._ensure_bars_index()) & set(secs.index[secs["type"] == "common"]))
        bars = load_adjusted_bars(store, tickers, days[0], days[-1], sessions=set(days))
        bench = load_benchmark(store, days[0], days[-1], sessions=set(days))
        w = {k: bars.pivot(index="date", columns="ticker", values=k).reindex(days) for k in ("open", "close", "raw_close", "volume")}
        del bars
    regime = market_regime(bench)
    m = moves(w, days, "2014-01-01", B.split_dates(store._read_table("corporate_actions")))
    del w
    rep = earnings_sessions(pd.read_parquet(os.path.join(data_dir, "earnings.parquet")), days)
    m["reported"] = [k in rep for k in zip(m["ticker"], m["date"])]
    print(f"{len(m):,} moves ({time.time() - t0:.0f}s)", flush=True)
    out = {"end": days[-1], "size": {}, "reason": {}}
    for side, s in (("up", m["ret"] > 0), ("down", m["ret"] < 0)):
        for band, lo, hi in (("5-10", .05, .10), ("10-20", .10, .20), ("20+", .20, 99)):
            for k, e in (("earnings", m["reported"]), ("other", ~m["reported"])):
                g = m[s & e & m["ret"].abs().between(lo, hi, inclusive="left")]
                out["size"][f"{side}/{band}/{k}"] = r = {h: result(g, h, regime) for h in HOLDS}
                show(f"{side}/{band}/{k}", r)
    big = m[(m["ret"].abs() >= 0.10) & (m["date"] >= "2021-01-01") & (m["date"] <= days[-6])]
    s = pd.concat([g.sample(min(len(g), a.sample // 2), random_state=SEED) for _, g in big.groupby(big["ret"] > 0)])
    print(f"sampling {len(s):,} of {len(big):,}", flush=True)
    before = dict(zip(days[1:], days[:-1]))
    names = secs["name"].fillna("").to_dict()
    heads = fetch(s, names, before, EODHDAdapter(os.environ.get("EODHD_API_TOKEN", "")), os.path.join(data_dir, "lab", "move_headlines.parquet"))
    s = s.merge(heads, on=["ticker", "date"])
    print(f"headlines for {len(s):,} ({time.time() - t0:.0f}s)", flush=True)

    def why(t, d, titles, reported):
        arts = [{"date": x[0], "title": x[1]} for x in json.loads(titles) if str(x[0]) >= f"{before[d]}T20:00"]
        return reason(arts, t, names.get(t, ""), reported)
    got = [why(*k) for k in zip(s["ticker"], s["date"], s["titles"], s["reported"])]
    s["reason"], s["headline"] = [g[0] for g in got], [g[1]["title"] if g[1] else None for g in got]
    for side, k in (("up", s["ret"] > 0), ("down", s["ret"] < 0)):
        for why_ in sorted(s["reason"].unique()):
            g = s[k & (s["reason"] == why_)]
            out["reason"][f"{side}/{why_}"] = r = {h: result(g, h, regime) for h in HOLDS}
            show(f"{side}/{why_}", r)
    s.drop(columns="titles").to_parquet(os.path.join(a.out or os.path.join(data_dir, "lab", "runs"), f"{days[-1]}_overreaction_moves.parquet"), index=False)
    with open(os.path.join(a.out or os.path.join(data_dir, "lab", "runs"), f"{days[-1]}_overreaction.json"), "w") as f:
        json.dump(out, f, indent=1)
    print(f"done ({time.time() - t0:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

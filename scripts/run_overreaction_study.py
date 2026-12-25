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

from barstore import sessions                                    # noqa: E402
from barstore.adapters.eodhd import EODHDAdapter                 # noqa: E402
from barstore.lab.panel import load_adjusted_bars, load_benchmark, market_regime  # noqa: E402
from barstore.lab.verdict import judge                           # noqa: E402
from barstore.news_reason import reason                          # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOLDS, SEED = (1, 5, 21), 7


def moves(bars: pd.DataFrame, days: list[str], start: str) -> pd.DataFrame:
    """Every eligible 5%+ move with its later returns less the average eligible stock."""
    w = {k: bars.pivot(index="date", columns="ticker", values=k).reindex(days) for k in ("open", "close", "raw_close")}
    dv = (w["raw_close"] * bars.pivot(index="date", columns="ticker", values="volume").reindex(days)).rolling(20, min_periods=20).mean()
    ok = (w["raw_close"].shift(1) >= 5) & (dv.shift(1) >= 5e6)
    ret = w["close"] / w["close"].shift(1) - 1
    ok &= ret.notna() & (w["raw_close"].index.to_numpy() >= start)[:, None]
    big = ok & (ret.abs() >= 0.05)
    out = ret.where(big).stack().rename("ret").to_frame()
    out["dollar_volume"] = dv.shift(1).stack().reindex(out.index)
    for h in HOLDS:
        f = (w["close"].shift(-h) / w["open"].shift(-1) - 1).where(ok)
        f = f.clip(f.quantile(0.01, axis=1), f.quantile(0.99, axis=1), axis=0)
        out[f"x_{h}"] = f.sub(f.mean(axis=1), axis=0).stack().reindex(out.index)
    return out.rename_axis(["date", "ticker"]).reset_index()


def earnings_sessions(earn: pd.DataFrame, days: list[str]) -> set:
    """(ticker, session) pairs whose close-to-close move holds the reaction to a report. Reports
    with no stated time count for both sessions they could move."""
    d = np.asarray(days)
    e = earn[["ticker", "report_date", "timing"]].dropna(subset=["report_date"])
    i = np.searchsorted(d, e["report_date"].astype(str).to_numpy())
    t = e["timing"].fillna("").astype(str).str.lower()
    out = set()
    for m, k in ((~t.str.contains("after"), 0), (~t.str.contains("before"), 1)):
        j = i[m.to_numpy()] + k
        good = j < len(d)
        out |= set(zip(e["ticker"][m].to_numpy()[good], d[j[good]]))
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
    done = pd.concat([done, pd.DataFrame(new)], ignore_index=True) if new else done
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
    a = ap.parse_args()
    t0 = time.time()
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    store = BarStore(data_dir)
    raw = store._read_table("bars")
    cov = sessions.session_coverage(raw[raw["date"] >= "2013-06-01"])
    del raw
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index)
    secs = store._read_table("securities").drop_duplicates("ticker").set_index("ticker")
    tickers = sorted(set(store._ensure_bars_index()) & set(secs.index[secs["type"] == "common"]))
    bars = load_adjusted_bars(store, tickers, days[0], days[-1], sessions=set(days))
    regime = market_regime(load_benchmark(store, days[0], days[-1], sessions=set(days)))
    m = moves(bars, days, "2014-01-01")
    del bars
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
    heads = fetch(s, names, before, EODHDAdapter(os.environ["EODHD_API_TOKEN"]), os.path.join(data_dir, "lab", "move_headlines.parquet"))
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
    s.drop(columns="titles").to_parquet(os.path.join(data_dir, "lab", "runs", f"{days[-1]}_overreaction_moves.parquet"), index=False)
    with open(os.path.join(data_dir, "lab", "runs", f"{days[-1]}_overreaction.json"), "w") as f:
        json.dump(out, f, indent=1)
    print(f"done ({time.time() - t0:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

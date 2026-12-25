# scripts/run_runner_study.py
"""Runner study (docs/superpowers/specs/2026-12-25-runner-study-design.md). No API calls.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_runner_study.py [--cache DIR]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import numpy as np                                               # noqa: E402
import pandas as pd                                              # noqa: E402

from barstore import sessions                                    # noqa: E402
from barstore.lab import runners as R                            # noqa: E402
from barstore.lab.event_signals import earnings_events           # noqa: E402
from barstore.lab.panel import load_adjusted_bars, market_regime  # noqa: E402
from barstore.lab.verdict import judge, pass_t                   # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOAD_FROM, FROM = "2011-10-01", "2013-01-02"
FIELDS = ("open", "high", "low", "close", "volume", "raw_close", "dollar_volume")


def load(data_dir: str, cache: str | None):
    files = {k: os.path.join(cache, f"rs_{k}.parquet") for k in (*FIELDS, "bench")} if cache else {}
    if files and all(os.path.exists(f) for f in files.values()):
        w = {k: pd.read_parquet(f) for k, f in files.items()}
        return R.Bars(*(w[k] for k in FIELDS)), w["bench"]
    store = BarStore(data_dir)
    raw = store._read_table("bars")[["ticker", "date", "close", "volume"]]
    raw = raw[raw["date"] >= LOAD_FROM]
    cov = sessions.session_coverage(raw)
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index)
    secs = store._read_table("securities")
    common = set(secs.loc[secs["type"] == "common", "ticker"])
    busy = (raw["close"] * raw["volume"] >= 5e6).groupby(raw["ticker"]).sum()
    names = sorted(common & set(busy[busy >= 42].index))
    bars = load_adjusted_bars(store, names, days[0], days[-1], sessions=set(days))
    bars["dollar_volume"] = bars["raw_close"] * bars["volume"]
    bars["volume"] = bars["dollar_volume"] / bars["split_close"].where(bars["split_close"] > 0)
    w = {k: bars.pivot(index="date", columns="ticker", values=k).astype("float32") for k in FIELDS}
    bench = store.benchmark(days[0], days[-1], as_of=days[-1]).set_index("date")[["open", "close"]].reindex(w["close"].index)
    for k, f in files.items():
        (bench if k == "bench" else w[k]).to_parquet(f)
    return R.Bars(*(w[k] for k in FIELDS)), bench


def beat_days(data_dir: str, like: pd.DataFrame) -> pd.DataFrame:
    e = earnings_events(pd.read_parquet(os.path.join(data_dir, "earnings.parquet")), np.asarray(like.index))
    e = e[(e["actual"] > e["estimate"]) & e["ticker"].isin(like.columns)]
    return e.assign(x=True).pivot(index="avail", columns="ticker", values="x").reindex(like.index)


def days_to_cover(data_dir: str, b: R.Bars) -> pd.DataFrame:
    """Latest published short interest over the usual 20-day volume at that time, both as traded."""
    s = pd.read_parquet(os.path.join(data_dir, "flow", "short_interest.parquet"),
                        columns=["ticker", "settlement_date", "available_from", "short_interest"])
    s = s[s["available_from"].notna() & s["ticker"].isin(b.close.columns)]
    s = s.sort_values(["available_from", "settlement_date"]).drop_duplicates(["ticker", "available_from"], keep="last")
    w = s.pivot(index="available_from", columns="ticker", values="short_interest")
    days = b.close.index
    w = w.reindex(w.index.union(days)).ffill(limit=30).reindex(index=days, columns=b.close.columns)
    shares = b.dollar_volume / b.raw_close
    return w / shares.rolling(20, min_periods=15).mean()


def run(data_dir: str, cache: str | None = None, progress=print) -> dict:
    t0 = time.time()
    b, bench = load(data_dir, cache)
    progress(f"{b.close.shape[1]} stocks, {b.close.index[0]}..{b.close.index[-1]} ({time.time() - t0:.0f}s)")
    uni = R.universe(b)
    uni.loc[uni.index < FROM] = False
    pat = R.patterns(b, bench["close"], beat_days(data_dir, b.close), days_to_cover(data_dir, b))
    out, dec = R.outcomes(b, uni), R.jumpiness(b, uni)
    peers = {k: R.against_peers(x, dec) for k, x in out.items()}
    progress(f"patterns and outcomes ready ({time.time() - t0:.0f}s)")
    regime = market_regime(bench.reset_index())
    spy = {h: bench["close"].shift(-h) / bench["open"].shift(-1) - 1 for h in R.HORIZONS}
    base = {k: float(out[k].mean(axis=1).mean()) for k in ("run", "crash")}
    rows = {}
    for name in R.PATTERNS:
        f = R.spaced(pat[name] & uni & dec.notna())
        n = int((f & out["run"].notna()).sum().sum())
        r = {"events": n, "today": sorted(f.columns[(pat[name] & uni).iloc[-1]])}
        for k in ("run", "crash"):
            d = R.daily(peers[k], f)
            r[k] = {"rate": float(R.daily(out[k], f).mean()), "extra": float(d.mean()), "t": pass_t(d, R.WINDOW)}
        for h in R.HORIZONS:
            d = R.daily(peers[f"ret_{h}"], f)
            v = judge(d, h, regime)
            plain = R.daily(out[f"ret_{h}"], f)
            r[f"ret_{h}"] = {"vs_peers": float(d.mean()), "t": v.t, "positive_periods": v.positive_periods, "periods": v.periods,
                             "up": v.up_mean, "down": v.down_mean, "passed": bool(v.passed), "reasons": list(v.reasons),
                             "plain": float(plain.mean()), "vs_spy": float((plain - spy[h].reindex(plain.index)).mean())}
        r["spots_runs"] = bool(r["run"]["t"] >= 3 and r["run"]["extra"] > max(0.0, r["crash"]["extra"]))
        r["worth_buying"] = r["ret_21"]["passed"]
        rows[name] = r
    res = {"end": b.close.index[-1], "stocks_a_day": float(uni.loc[FROM:].sum(axis=1).mean()), "base": base, "patterns": rows}
    folder = os.path.join(data_dir, "lab", "runs")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, f"{res['end']}_runners.json"), "w") as f:
        json.dump(res, f, indent=1, default=lambda x: x.item() if hasattr(x, "item") else str(x))
    progress(f"done ({time.time() - t0:.0f}s)")
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache")
    r = run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")), ap.parse_args().cache,
            progress=lambda m: print(m, flush=True))
    print(f"average stock: runs {r['base']['run']:.1%}, crashes {r['base']['crash']:.1%}; {r['stocks_a_day']:.0f} stocks a day")
    for n, x in r["patterns"].items():
        print(f"{n:22s} n {x['events']:6d} | run {x['run']['rate']:.1%} ({x['run']['extra']:+.1%} vs peers, t {x['run']['t']:.1f}) "
              f"crash {x['crash']['rate']:.1%} ({x['crash']['extra']:+.1%}, t {x['crash']['t']:.1f}) | "
              + " | ".join(f"{h}d {x[f'ret_{h}']['vs_peers']:+.2%} t {x[f'ret_{h}']['t']:.1f} {x[f'ret_{h}']['positive_periods']}/{len(x[f'ret_{h}']['periods'])} "
                           f"SPY {x[f'ret_{h}']['vs_spy']:+.2%}" for h in R.HORIZONS)
              + f" | {'SPOTS ' if x['spots_runs'] else ''}{'BUY' if x['worth_buying'] else ''} | now {len(x['today'])}: {x['today'][:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# scripts/run_bounce_study.py
"""Which drops bounce? (specs/2026-12-25-drops-that-bounce-design.md). No API calls.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_bounce_study.py
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import numpy as np                                                # noqa: E402
import pandas as pd                                               # noqa: E402

from barstore import sessions                                    # noqa: E402
from barstore.lab import bad_prices as B                         # noqa: E402
from barstore.lab.bounce import insider_signal_days              # noqa: E402
from barstore.lab.panel import load_adjusted_bars, load_benchmark, market_regime  # noqa: E402
from barstore.lab.verdict import judge                           # noqa: E402
from barstore.movers import earnings_sessions                    # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOLDS = (5, 21, 63)


def main() -> int:
    t0 = time.time()
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    store = BarStore(data_dir)
    cache = os.environ.get("STUDY_CACHE")                     # prepared prices, to rerun in seconds
    if cache and os.path.exists(cache):
        days, bench, W = pd.read_pickle(cache)
    else:
        raw = store._read_table("bars")
        cov = sessions.session_coverage(raw[raw["date"] >= "2012-10-01"])
        del raw
        days = sorted(cov[cov >= sessions.MIN_COVERAGE].index)
        secs = store._read_table("securities").drop_duplicates("ticker")
        tickers = sorted(set(store._ensure_bars_index()) & set(secs[secs["type"] == "common"]["ticker"]))
        bars = load_adjusted_bars(store, tickers, days[0], days[-1], sessions=set(days))
        bench = load_benchmark(store, days[0], days[-1], sessions=set(days))
        W = {k: bars.pivot(index="date", columns="ticker", values=k).reindex(days) for k in ("open", "close", "raw_close", "volume")}
        del bars
        if cache:
            pd.to_pickle((days, bench, W), cache)
    D = np.array(days)
    regime = market_regime(bench)
    spy = bench.drop_duplicates("date").set_index("date").reindex(days)
    print(f"prices ({time.time() - t0:.0f}s)", flush=True)
    cols = W["close"].columns.to_numpy()
    col = {t: i for i, t in enumerate(cols)}
    O, C, V = (W[k].to_numpy(dtype=float) for k in ("open", "close", "volume"))
    dv = (W["raw_close"] * W["volume"]).rolling(20, min_periods=20).mean()
    ret = W["close"] / W["close"].shift(1) - 1
    ok = (W["raw_close"].shift(1) >= 5) & (dv.shift(1) >= 5e6) & ret.notna()
    ok &= (D >= "2014-01-01")[:, None]
    OK = ok.to_numpy()
    r, c = np.nonzero(OK & (ret.to_numpy() <= -0.10))
    high = (W["close"].shift(1) / W["close"].shift(1).rolling(252, min_periods=200).max()).to_numpy()
    earn = pd.read_parquet(os.path.join(data_dir, "earnings.parquet"))
    beat = earnings_sessions(earn[earn["actual"] > earn["estimate"]], days)
    ins = pd.read_parquet(os.path.join(data_dir, "insider.parquet"))
    drops = pd.DataFrame({"i": r, "ticker": cols[c]})
    groups: dict[str, list[tuple[int, int, int]]] = {}                 # (signal row, column, first row to check for bad prices)
    for name, k in (("insiders buy", 1), ("several insiders buy", 2)):
        got = insider_signal_days(drops, ins, days, need=k)
        groups[name] = [(s, col[t], i) for i, t, s in zip(got["i"], got["ticker"], got["signal"])]
    groups["beat, but fell"] = [(i, j, i) for i, j in zip(r, c) if (cols[j], days[i]) in beat]
    DV = dv.shift(1).to_numpy()
    groups["large, busy stocks"] = [(i, j, i) for i, j in zip(r, c) if DV[i, j] >= 100e6]
    groups["fallen leaders"] = [(i, j, i) for i, j in zip(r, c) if high[i, j] >= 0.90]
    si = pd.read_parquet(os.path.join(data_dir, "flow", "short_interest.parquet"), columns=["available_from", "ticker", "finra_days_to_cover"]).dropna()
    si = si[si["ticker"].isin(col)]
    si["d"] = D[np.minimum(np.searchsorted(D, si["available_from"].astype(str)), len(D) - 1)]
    dtc = si.pivot_table(index="d", columns="ticker", values="finra_days_to_cover", aggfunc="last").reindex(index=days, columns=cols).ffill(limit=30)
    top = dtc.where(ok).rank(axis=1, pct=True) >= 0.9
    up5 = W["close"] / W["close"].shift(5) - 1 >= 0.10
    a, b_ = np.nonzero((top & up5 & ok).to_numpy())
    groups["squeeze"] = [(i, j, i) for i, j in zip(a, b_)]
    groups["all drops"] = [(i, j, i) for i, j in zip(r, c)]
    dec = ((ret.rolling(60, min_periods=60).std().shift(1).where(ok).rank(axis=1, pct=True) * 10).clip(upper=9.999) // 1).to_numpy()
    splits = B.split_dates(store._read_table("corporate_actions"))
    F, AVG, PEER, SPY = {}, {}, {}, {}
    for h in HOLDS:
        f = (W["close"].shift(-h) / W["open"].shift(-1) - 1)
        e = f.where(ok)
        lo, hi = e.quantile(.01, axis=1), e.quantile(.99, axis=1)
        F[h], E = f.clip(lo, hi, axis=0).to_numpy(), e.clip(lo, hi, axis=0).to_numpy()
        with np.errstate(all="ignore"):
            AVG[h] = np.nanmean(E, axis=1)
            PEER[h] = np.array([np.nanmean(np.where(dec == k, E, np.nan), axis=1) for k in range(10)])
        SPY[h] = (spy["close"].shift(-h) / spy["open"].shift(-1) - 1).to_numpy()
    print(f"ready ({time.time() - t0:.0f}s)", flush=True)
    seen: dict = {}

    def bad(i, j, last):
        k = (i, j, last)
        if k not in seen:
            s = slice(max(i - 1, 0), last + 1)
            have = ~np.isnan(O[s, j]) & ~np.isnan(C[s, j])
            seen[k] = B.why_bad(D[s][have], O[s, j][have], C[s, j][have], V[s, j][have], splits.get(cols[j], [])) is not None
        return seen[k]
    out: dict = {"end": days[-1]}
    for name, ev in groups.items():
        for h in HOLDS:
            x = pd.DataFrame([(days[s], F[h][s, j], SPY[h][s], AVG[h][s], PEER[h][int(dec[i, j]), s] if dec[i, j] == dec[i, j] else np.nan)
                              for s, j, i in ev if s + h < len(days) and F[h][s, j] == F[h][s, j] and not bad(i, j, s + h)],
                             columns=["date", "raw", "spy", "avg", "peer"])
            cell = {"n": int(len(x)), "days": int(x["date"].nunique()), "raw": float(x["raw"].mean()), "win": float((x["raw"] > 0).mean())}
            for k in ("spy", "avg", "peer"):
                d = x["raw"] - x[k]
                day = d.groupby(x["date"]).mean().sort_index()
                if len(day.dropna()) < 100:
                    cell[k] = {"per_trade": float(d.mean()), "t": None, "passed": False}
                    continue
                v = judge(day.dropna(), h, regime)
                cell[k] = {"per_trade": float(d.mean()), "median": float(d.median()), "day": float(v.mean), "t": float(v.t), "periods": v.positive_periods,
                           "up": float(v.up_mean), "down": float(v.down_mean), "passed": bool(v.passed)}
            cell["passed"] = cell["spy"]["passed"] and cell["avg"]["passed"]
            cell["years_vs_spy"] = {y: round(float(z), 4) for y, z in (x["raw"] - x["spy"]).groupby(x["date"].str[:4]).mean().items()}
            out[f"{name}/{h}"] = cell
            print(f"{name:22s} {h:2d}d n {cell['n']:6d} raw {cell['raw']:+.2%} win {cell['win']:.0%} | " + " | ".join(
                f"vs {k} {cell[k]['per_trade']:+.2%} (day {cell[k].get('day', 0):+.2%} t {cell[k]['t'] or 0:.1f} {cell[k].get('periods', 0)}/5 up {cell[k].get('up', 0):+.1%} dn {cell[k].get('down', 0):+.1%})" for k in ("spy", "avg", "peer")) + (" PASS" if cell["passed"] else ""), flush=True)
    with open(os.path.join(data_dir, "lab", "runs", f"{days[-1]}_bounce.json"), "w") as fh:
        json.dump(out, fh, indent=1)
    print(f"done ({time.time() - t0:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# scripts/run_overreaction_checks.py
"""Follow-up checks of the overreaction study (see the end of its spec). No API calls.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_overreaction_checks.py
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

import numpy as np                                                # noqa: E402
import pandas as pd                                               # noqa: E402

from barstore import sessions                                    # noqa: E402
from barstore.lab import bad_prices as B                       # noqa: E402
from barstore.lab.panel import load_adjusted_bars, load_benchmark, market_regime  # noqa: E402
from barstore.lab.verdict import judge                           # noqa: E402
from barstore.movers import earnings_sessions                    # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    t0 = time.time()
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    store = BarStore(data_dir)
    raw = store._read_table("bars")
    cov = sessions.session_coverage(raw[raw["date"] >= "2013-06-01"])
    del raw
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index)
    secs = store._read_table("securities").drop_duplicates("ticker")
    tickers = sorted(set(store._ensure_bars_index()) & set(secs[secs["type"] == "common"]["ticker"]))
    bars = load_adjusted_bars(store, tickers, days[0], days[-1], sessions=set(days))
    bench = load_benchmark(store, days[0], days[-1], sessions=set(days))
    regime = market_regime(bench)
    b = bench.drop_duplicates("date").set_index("date").reindex(days)
    spy_day = b["close"] / b["close"].shift(1) - 1
    W = {k: bars.pivot(index="date", columns="ticker", values=k).reindex(days) for k in ("open", "close", "raw_close", "volume")}
    del bars
    dv = (W["raw_close"] * W["volume"]).rolling(20, min_periods=20).mean().shift(1)
    ret = W["close"] / W["close"].shift(1) - 1
    ok = (W["raw_close"].shift(1) >= 5) & (dv >= 5e6) & ret.notna()
    ok &= (np.array(days) >= "2014-01-01")[:, None]
    dec = (ret.rolling(60, min_periods=60).std().shift(1).where(ok).rank(axis=1, pct=True) * 10).clip(upper=9.999) // 1
    rep = earnings_sessions(pd.read_parquet(os.path.join(data_dir, "earnings.parquet")), days)
    big = ok & (ret.abs() >= 0.10)
    r, c = np.nonzero(big.to_numpy())
    cols = big.columns.to_numpy()
    m = pd.DataFrame({"date": np.array(days)[r], "ticker": cols[c], "ret": ret.to_numpy()[r, c]})
    m["reported"] = [k in rep for k in zip(m["ticker"], m["date"])]
    splits = B.split_dates(store._read_table("corporate_actions"))
    O, C, V = (W[k].to_numpy() for k in ("open", "close", "volume"))
    bad = []
    for i, j in zip(r, c):                            # the move itself and the 21 sessions after it
        k = slice(max(i - 1, 0), i + 22)
        o_, c_, v_, d_ = O[k, j], C[k, j], V[k, j], np.array(days)[k]
        have = ~np.isnan(o_) & ~np.isnan(c_)
        bad.append(B.why_bad(d_[have], o_[have], c_[have], v_[have], splits.get(cols[j], [])))
    m["bad"] = bad
    print("dropped for bad prices:", m["bad"].value_counts().to_dict(), "of", len(m))
    keep = m["bad"].isna().to_numpy()
    m, r, c = m[keep].reset_index(drop=True), r[keep], c[keep]
    m["panic"] = m["date"].map(spy_day <= -0.02)
    for h in (5, 21):
        f = (W["close"].shift(-h) / W["open"].shift(-1) - 1).where(ok)
        f = f.clip(f.quantile(0.01, axis=1), f.quantile(0.99, axis=1), axis=0)
        F, D = f.to_numpy(), dec.to_numpy()
        peer = np.full_like(F, np.nan)
        for k in range(10):
            x = np.where(D == k, F, np.nan)
            with np.errstate(all="ignore"):
                peer = np.where(D == k, np.nanmean(x, axis=1)[:, None], peer)
        m[f"raw_{h}"] = F[r, c]
        m[f"peer_{h}"] = (F - peer)[r, c]
        m[f"avg_{h}"] = F[r, c] - np.nanmean(F, axis=1)[r]
        m[f"spy_{h}"] = F[r, c] - (b["close"].shift(-h) / b["open"].shift(-1) - 1).to_numpy()[r]
    print(f"{len(m):,} moves of 10%+ ({time.time() - t0:.0f}s)", flush=True)
    quiet = ~m["reported"]
    groups = {"jump, no earnings": (quiet & (m.ret > 0), -1), "jump 20%+, no earnings": (quiet & (m.ret >= .2), -1),
              "drop, no earnings": (quiet & (m.ret < 0), 1), "drop 20%+, no earnings": (quiet & (m.ret <= -.2), 1),
              "drop, no earnings, panic day": (quiet & (m.ret < 0) & m.panic, 1),
              "drop, no earnings, other day": (quiet & (m.ret < 0) & ~m.panic, 1),
              "jump, no earnings, SPY-down day": (quiet & (m.ret > 0) & (m["date"].map(spy_day) < 0), -1)}
    out = {}
    for name, (sel, side) in groups.items():
        g = m[sel]
        for h in (5, 21):
            cell = {"n": int(len(g)), "days": int(g["date"].nunique())}
            for k in ("raw", "spy", "avg", "peer"):
                x = (side * g[f"{k}_{h}"]).dropna()
                d = x.groupby(g["date"]).mean().sort_index()
                s = 1 if d.mean() >= 0 else -1
                v = judge(s * d, h, regime)
                cell[k] = {"per_move": float(x.mean()), "median": float(x.median()), "win": float((x > 0).mean()), "per_day": float(d.mean()),
                           "t": s * float(v.t), "periods": v.positive_periods, "up": s * float(v.up_mean), "down": s * float(v.down_mean), "passed": bool(v.passed)}
            yr = (side * g[f"spy_{h}"]).groupby(g["date"].str[:4]).mean()
            cell["years_vs_spy"] = {k: round(float(v), 4) for k, v in yr.items()}
            out[f"{name}/{h}"] = cell
            print(f"{name:32s} {h:2d}d n {cell['n']:6d} days {cell['days']:4d} | " + " | ".join(
                f"{k} {cell[k]['per_move']:+.2%} (day {cell[k]['per_day']:+.2%}, t {cell[k]['t']:.1f}, {cell[k]['periods']}/5, win {cell[k]['win']:.0%}){'*' if cell[k]['passed'] else ''}" for k in ("raw", "spy", "avg", "peer")))
            if "panic" in name:
                print("    years vs SPY", cell["years_vs_spy"])
    with open(os.path.join(data_dir, "lab", "runs", f"{days[-1]}_overreaction_checks.json"), "w") as f:
        json.dump(out, f, indent=1)
    f = (W["close"].shift(-5) / W["open"].shift(-1) - 1).where(ok)
    f = f.clip(f.quantile(.01, axis=1), f.quantile(.99, axis=1), axis=0)
    F, at, col = f.to_numpy(), {d: i for i, d in enumerate(days)}, {t: i for i, t in enumerate(cols)}
    timed = earnings_sessions(pd.read_parquet(os.path.join(data_dir, "earnings.parquet")).dropna(subset=["timing"]), days)
    e = pd.DataFrame([(days[at[d] - 6], F[at[d] - 6, col[t]]) for t, d in timed if t in col and at[d] >= 6], columns=["date", "raw"]).dropna()
    e["spy"] = e["raw"] - e["date"].map(b["close"].shift(-5) / b["open"].shift(-1) - 1)
    for k in ("raw", "spy"):
        d = e.groupby("date")[k].mean().sort_index()
        v = judge(d, 5, regime)
        print(f"before earnings, {k}: per event {e[k].mean():+.2%}, day {d.mean():+.2%} t {v.t:.1f} {v.positive_periods}/5 up {v.up_mean:+.2%} down {v.down_mean:+.2%} n {len(e)}")
    print(f"done ({time.time() - t0:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

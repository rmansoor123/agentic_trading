# scripts/run_library_batch.py
"""Six library strategies on data already on disk (specs/2026-12-25-stops-and-library-tests-design.md).

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_library_batch.py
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
from barstore.lab.panel import load_adjusted_bars, load_benchmark, market_regime  # noqa: E402
from barstore.lab.verdict import judge                           # noqa: E402
from barstore.movers import earnings_sessions                    # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ETFS = ["SPY", "EFA", "EEM", "IEF", "TLT", "GLD", "DBC", "VNQ"]


def lab(s: pd.Series, h: int, regime) -> dict:
    s = s.dropna().sort_index()
    v = judge(s, h, regime)
    return {"mean": float(v.mean), "t": float(v.t), "periods": v.positive_periods, "up": float(v.up_mean), "down": float(v.down_mean),
            "n": int(len(s)), "passed": bool(v.passed)}


def two_sample(a: pd.Series, b: pd.Series) -> float:
    return float((a.mean() - b.mean()) / np.sqrt(a.var() / len(a) + b.var() / len(b)))


def main() -> int:
    t0 = time.time()
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    store = BarStore(data_dir)
    raw = store._read_table("bars")
    cov = sessions.session_coverage(raw[raw["date"] >= "2007-06-01"])
    del raw
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index)
    secs = store._read_table("securities").drop_duplicates("ticker")
    have = set(store._ensure_bars_index())
    out: dict = {"end": days[-1]}

    spy = store.benchmark("1993-01-01", days[-1], as_of=days[-1]).drop_duplicates("date").set_index("date")
    r = spy["close"].pct_change().dropna()
    month = pd.Series(r.index.str[:7], index=r.index)
    from_start, from_end = month.groupby(month).cumcount(), month.groupby(month).cumcount(ascending=False)
    turn = (from_start < 3) | (from_end < 1)
    half = r.index < r.index[len(r) // 2]
    out["turn_of_month"] = {"turn": float(r[turn].mean()), "other": float(r[~turn].mean()), "t": two_sample(r[turn], r[~turn]),
                            "halves": [float(r[turn & h].mean() - r[~turn & h].mean()) for h in (half, ~half)],
                            "since_2013": float(r[turn & (r.index >= "2013")].mean() - r[~turn & (r.index >= "2013")].mean())}
    night, daytime = (spy["open"] / spy["close"].shift(1) - 1).dropna(), (spy["close"] / spy["open"] - 1).iloc[1:]
    diff = night - daytime
    out["overnight"] = {"night": float(night.mean()), "day": float(daytime.mean()), "t": float(diff.mean() / diff.std() * np.sqrt(len(diff))),
                        "halves": [float(diff[h].mean()) for h in (half, ~half)], "night_year": float(night.mean() * 252), "hold_year": float(r.mean() * 252)}
    px = {}
    for t in ETFS:
        h = spy if t == "SPY" else store.history(t, "2000-01-01", days[-1], as_of=days[-1])
        if len(h):
            px[t] = h["close"] if t == "SPY" else h.drop_duplicates("date").set_index("date")["close"]
    m = pd.DataFrame(px).sort_index()
    m.index = pd.to_datetime(m.index)
    m = m.resample("ME").last()
    ret, on = m.pct_change(), (m / m.shift(12) - 1 > 0).shift(1)
    known = m.shift(13).notna() & ret.notna()
    trend, hold = ret.where(on.fillna(False).astype(bool), 0.0).where(known).mean(axis=1).dropna(), ret.where(known).mean(axis=1).dropna()
    keep = known.sum(axis=1) >= 6
    trend, hold = trend[keep.reindex(trend.index)], hold[keep.reindex(hold.index)]
    sharpe = lambda x: float(x.mean() / x.std() * np.sqrt(12))      # noqa: E731
    down = lambda x: float(((1 + x).cumprod() / (1 + x).cumprod().cummax() - 1).min())      # noqa: E731
    k = len(trend) // 2
    d = trend - hold
    out["trend_etfs"] = {"etfs": list(px), "from": str(trend.index[0])[:7], "months": int(len(trend)), "trend_year": float(trend.mean() * 12), "hold_year": float(hold.mean() * 12),
                         "t_return": float(d.mean() / d.std() * np.sqrt(len(d))), "sharpe": [sharpe(trend), sharpe(hold)],
                         "sharpe_halves": [[sharpe(trend[:k]), sharpe(hold[:k])], [sharpe(trend[k:]), sharpe(hold[k:])]],
                         "worst_fall": [down(trend), down(hold)], "worst_fall_spy": down(ret["SPY"].reindex(trend.index)),
                         "spy_sharpe": sharpe(ret["SPY"].reindex(trend.index)), "spy_year": float(ret["SPY"].reindex(trend.index).mean() * 12)}
    for name in ("turn_of_month", "overnight", "trend_etfs"):
        print(name, json.dumps(out[name]), flush=True)

    tickers = sorted(have & set(secs[secs["type"] == "common"]["ticker"]))
    bars = load_adjusted_bars(store, tickers, days[0], days[-1], sessions=set(days))
    regime = market_regime(load_benchmark(store, days[0], days[-1], sessions=set(days)))
    W = {c: bars.pivot(index="date", columns="ticker", values=c).reindex(days).astype("float32") for c in ("open", "close", "raw_close", "volume")}
    del bars
    print(f"prices ({time.time() - t0:.0f}s)", flush=True)
    dv = (W["raw_close"].astype("float64") * W["volume"]).rolling(20, min_periods=20).mean()
    ok = (W["raw_close"] >= 5) & (dv >= 5e6)
    S = np.array(days)

    rep = earnings_sessions(pd.read_parquet(os.path.join(data_dir, "earnings.parquet")).dropna(subset=["timing"]), days)
    f = (W["close"].shift(-5) / W["open"].shift(-1) - 1).where(ok)         # list day d: open d+1 .. close d+5, report session d+6
    f = f.clip(f.quantile(.01, axis=1), f.quantile(.99, axis=1), axis=0)
    x = f.sub(f.mean(axis=1), axis=0)
    col = {t: i for i, t in enumerate(x.columns)}
    pos = {d: i for i, d in enumerate(days)}
    X = x.to_numpy()
    got = [(days[pos[d] - 6], X[pos[d] - 6, col[t]]) for t, d in rep if t in col and pos[d] >= 6 and days[pos[d] - 6] >= "2013-01-01"]
    e = pd.DataFrame(got, columns=["date", "x"]).dropna()
    out["pre_earnings"] = {"events": int(len(e)), "per_event": float(e["x"].mean()), **lab(e.groupby("date")["x"].mean(), 5, regime)}
    print("pre_earnings", json.dumps(out["pre_earnings"]), flush=True)

    last = pd.Series(S, index=S).groupby(S.astype("U7")).last()
    C = W["close"].reindex(last.to_numpy())
    C.index = pd.PeriodIndex(last.index, freq="M")
    OKM = ok.reindex(last.to_numpy())
    OKM.index = C.index
    MR = C / C.shift(1) - 1
    nxt = MR.shift(-1).where(OKM)
    nxt = nxt.clip(nxt.quantile(.01, axis=1), nxt.quantile(.99, axis=1), axis=0)
    ex = nxt.sub(nxt.mean(axis=1), axis=0)
    season = pd.DataFrame(np.nan, index=C.index, columns=C.columns)
    for mo in range(1, 13):
        rows = MR.index.month == mo
        h = MR[rows].clip(-.5, 1.0).expanding(min_periods=5).mean()        # this month's average, through this year
        for per in h.index:                                                # used from the end of the month before, a year later
            tgt = per + 11
            if tgt in season.index:
                season.loc[tgt] = h.loc[per]
    ltr = C.shift(13) / C.shift(60) - 1
    for name, sig, best in (("seasonality", season, True), ("long_term_reversal", ltr, False)):
        rank = sig.where(OKM & nxt.notna()).rank(axis=1, pct=True)
        pick = rank > .8 if best else rank <= .2
        s = ex.where(pick).mean(axis=1).where(pick.sum(axis=1) >= 30)
        s = s[s.index >= pd.Period("2013-01", "M")].dropna()
        up = pd.Series([regime.get(d) for d in last.reindex(s.index.astype(str)).to_numpy()], index=s.index)
        t = float(s.mean() / s.std() * np.sqrt(len(s)))
        fifths = [float(a.mean()) for a in np.array_split(s, 5)]
        res = {"month": float(s.mean()), "t": t, "months": int(len(s)), "periods": sum(a > 0 for a in fifths), "up": float(s[up == "up"].mean()), "down": float(s[up == "down"].mean())}
        res["passed"] = t >= 3 and res["periods"] >= 4 and res["up"] > 0 and res["down"] > 0
        out[name] = res
        print(name, json.dumps(res), flush=True)
    with open(os.path.join(data_dir, "lab", "runs", f"{days[-1]}_library_batch.json"), "w") as fh:
        json.dump(out, fh, indent=1)
    print(f"done ({time.time() - t0:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

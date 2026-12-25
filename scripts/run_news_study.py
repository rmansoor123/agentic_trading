# scripts/run_news_study.py
"""News study (docs/superpowers/specs/2026-12-25-news-study-design.md). No API calls.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_news_study.py
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

import pandas as pd                                               # noqa: E402

from barstore import sessions                                    # noqa: E402
from barstore.lab import news_split as N                         # noqa: E402
from barstore.lab.catalog import full_registry                   # noqa: E402
from barstore.lab.conviction_check import split_diff             # noqa: E402
from barstore.lab.event_signals import load_event_tables         # noqa: E402
from barstore.lab.increment import side_score, top_n             # noqa: E402
from barstore.lab.panel import (benchmark_forward_returns, build_lab_panel, load_adjusted_bars,  # noqa: E402
                                load_benchmark, market_regime)
from barstore.lab.verdict import judge                           # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402
from run_conviction_check import LISTS                           # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FROM, MOVE = "2020-10-01", 0.05


def verdict(s: pd.Series, h: int, regime: pd.Series) -> dict:
    v = judge(s, h, regime)
    return {"mean": v.mean, "t": v.t, "positive_periods": v.positive_periods, "up": v.up_mean, "down": v.down_mean,
            "days": v.n_dates, "passed": bool(v.passed), "reasons": list(v.reasons)}


def main() -> int:
    t0 = time.time()
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    store = BarStore(data_dir)
    raw = store._read_table("bars")
    cov = sessions.session_coverage(raw[raw["date"] >= "2019-01-01"])
    del raw
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index)
    start = [d for d in days if d >= FROM][0]
    load = days[max(0, days.index(start) - 300)]
    secs = store._read_table("securities")
    common = secs[secs["type"] == "common"].drop_duplicates("ticker")
    fetched = set(pd.read_parquet(os.path.join(data_dir, "sentiment_fetched.parquet"))["ticker"])
    tickers = sorted(set(store._ensure_bars_index()) & set(common["ticker"]) & fetched)
    bars = load_adjusted_bars(store, tickers, load, days[-1], sessions=set(days))
    bench = load_benchmark(store, load, days[-1], sessions=set(days))
    reg = full_registry()
    sigs = [reg.get(s) for s in LISTS["all"][(3, "short")]]
    cols = sorted({s.column for s in sigs} | {"ret_1d"})
    p = build_lab_panel(bars, bench, cols, horizons=(5, 21), keep_from=start, events=load_event_tables(data_dir))
    del bars
    p["sector"] = p["ticker"].map(common.set_index("ticker")["sector"])
    print(f"panel {len(p):,} rows ({time.time() - t0:.0f}s)", flush=True)
    news = pd.read_parquet(os.path.join(data_dir, "sentiment.parquet"), columns=["ticker", "date", "count"])
    counts = N.counts_by_session(news[news["ticker"].isin(set(p["ticker"]))], [d for d in days if d >= "2020-06-01"])
    counts = counts.reindex(columns=sorted(set(p["ticker"])), fill_value=0.0)
    key = pd.MultiIndex.from_arrays([p["date"], p["ticker"]])
    for w in (5, 2):
        p[f"news_{w}"] = N.news_driven(counts, w).stack().reindex(key).fillna(False).to_numpy(dtype=bool)
    regime = market_regime(bench)
    spy = benchmark_forward_returns(bench, (5, 21))
    out: dict = {"end": days[-1], "short_list": {}, "moves": {}}

    score = side_score(p, sigs, "short")
    fifth = score.groupby(p["date"]).rank(pct=True) > 0.8
    picks = p.index.isin(top_n(p, score, p["sector"]))
    ret = -p["w_fwd_5"].astype("float64")
    for name, m in (("top_fifth", fifth.to_numpy()), ("top_20", picks)):
        g = p[m]
        r = ret[m]
        diff = split_diff(r, g["date"], (~g["news_5"]).astype(float)) if name == "top_fifth" else \
            (r[~g["news_5"]].groupby(g["date"]).mean() - r[g["news_5"]].groupby(g["date"]).mean()).dropna()
        out["short_list"][name] = {"news_share": float(g["news_5"].mean()), **verdict(diff, 5, regime)}
        for k, sel in (("quiet", ~g["news_5"]), ("news", g["news_5"])):
            d = r[sel].groupby(g["date"]).mean()
            avg = g["mkt_5"].astype("float64").groupby(g["date"]).first().reindex(d.index)
            out["short_list"][name][k] = {"short_return": float(d.mean()), "vs_avg_stock": float((d + avg).mean()),
                                          "vs_spy": float((d + spy[5].reindex(d.index)).mean()), "n": int(sel.sum())}
    for mv, sel in (("jump", p["ret_1d"] >= MOVE), ("drop", p["ret_1d"] <= -MOVE)):
        for k, nsel in (("news", p["news_2"]), ("quiet", ~p["news_2"])):
            g = p[sel & nsel]
            for h in (5, 21):
                d = (g[f"w_fwd_{h}"] - g[f"mkt_{h}"]).astype("float64").groupby(g["date"]).mean().dropna()
                plain = g[f"w_fwd_{h}"].astype("float64").groupby(g["date"]).mean()
                side = 1 if d.mean() >= 0 else -1
                out["moves"][f"{mv}/{k}/{h}"] = {"n": int(len(g)), "side": "long" if side > 0 else "short",
                                                 "vs_spy": float((side * (plain - spy[h].reindex(plain.index))).mean()),
                                                 **verdict(side * d, h, regime)}
    with open(os.path.join(data_dir, "lab", "runs", f"{days[-1]}_news.json"), "w") as f:
        json.dump(out, f, indent=1, default=float)
    for n, x in out["short_list"].items():
        print(n, f"news-driven {x['news_share']:.0%} | quiet minus news {x['mean']:+.2%} t {x['t']:.2f} {x['positive_periods']}/5 up {x['up']:+.2%} down {x['down']:+.2%}",
              {k: {a: round(b, 4) for a, b in x[k].items()} for k in ("quiet", "news")}, x["reasons"])
    for n, x in out["moves"].items():
        print(f"{n:14s} n {x['n']:6d} {x['side']:5s} vs avg {x['mean']:+.2%} t {x['t']:.2f} {x['positive_periods']}/5 up {x['up']:+.2%} down {x['down']:+.2%} vs SPY {x['vs_spy']:+.2%} {'PASS' if x['passed'] else ''}")
    print(f"done ({time.time() - t0:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

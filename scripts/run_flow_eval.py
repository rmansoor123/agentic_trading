"""Standalone evaluation of the buying/selling-pressure metrics.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_flow_eval.py [--limit N]

Pre-registered (spec docs/superpowers/specs/2026-12-19-flow-design.md): 14 metrics in a
fixed direction, horizons 5/21/63 sessions, universes all stocks and $2B+. Price metrics:
train 2010-2017, test 2018 onward. FINRA metrics (short volume from 2018-08, short
interest from 2018-01): train to 2021, test 2022 onward. The verdict reads the test
period with the signal lab's pass bar. No API calls. Writes
data/flow/runs/<date>.md and <date>.parquet.
"""
from __future__ import annotations

import argparse
import datetime as dt
import logging
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import numpy as np                                                # noqa: E402
import pandas as pd                                               # noqa: E402

from barstore import sessions                                    # noqa: E402
from barstore.flow import evaluate as E                          # noqa: E402
from barstore.flow import finra, panel as FP, pressure as P      # noqa: E402
from barstore.lab.panel import load_adjusted_bars, load_benchmark, market_regime   # noqa: E402
from barstore.lab.universes import share_counts                  # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("flow_eval")
HORIZONS = (5, 21, 63)
EVAL_START = "2010-01-04"
LOAD_START = "2009-06-01"
PRICE_TRAIN_END = "2017-12-31"
FINRA_TRAIN_END = "2021-12-31"
SANITY = ("LSCC", "2026-11-11", "2026-12-18")


def train_end(metric: str) -> str:
    return FINRA_TRAIN_END if metric in P.FINRA_METRICS else PRICE_TRAIN_END


def sanity(bars: pd.DataFrame, panel: pd.DataFrame) -> str:
    t, a, b = SANITY
    g = bars[bars["ticker"] == t].sort_values("date").reset_index(drop=True)
    if g.empty:
        return f"_{t}: no bars_\n"
    m = P.price_metrics(g)
    v = m["volume"].astype(float)
    avg50 = v.rolling(50, min_periods=50).mean().shift(1)
    ret = m["close"].pct_change()
    w = (m["date"] >= a) & (m["date"] <= b)
    acc = int(((ret > 0) & (v > avg50) & w).sum())
    dist = int(((ret < 0) & (v > avg50) & w).sum())
    ratio = v[w & (ret > 0)].sum() / v[w & (ret < 0)].sum()
    lines = [f"## Sanity: {t} {a} .. {b}", "",
             f"- accumulation days (up, volume above prior-50 average): **{acc}**",
             f"- distribution days (down, volume above prior-50 average): **{dist}**",
             f"- up-day volume / down-day volume: **{ratio:.2f}**", "",
             "| date | " + " | ".join(P.METRICS) + " |",
             "|---|" + "---|" * len(P.METRICS)]
    p = panel[(panel["ticker"] == t) & (panel["date"] >= a)].sort_values("date")
    for r in p.iloc[::5].itertuples():
        lines.append(f"| {r.date} | " + " | ".join(
            "-" if pd.isna(getattr(r, c)) else f"{getattr(r, c):.3g}" for c in P.METRICS) + " |")
    return "\n".join(lines) + "\n"


def render(res: pd.DataFrame, meta: dict, sanity_md: str) -> str:
    out = [f"# Flow evaluation {meta['run_date']}", "",
           f"Data {meta['first']} .. {meta['last']}; {meta['rows']:,} universe ticker-days "
           f"({meta['tickers']:,} tickers). Short volume {meta['sv_first']} .. {meta['sv_last']}; "
           f"short interest {meta['si_first']} .. {meta['si_last']} (by availability date).", "",
           "Series = top-quintile minus bottom-quintile forward return in the pre-registered "
           "direction. Verdict on the TEST period with the signal lab's pass bar "
           "(t >= 3 Newey-West, 4/5 periods, up and down markets) and a positive train mean.", "",
           f"**Passes: {int(res['passed'].sum())} of {len(res)}**", "",
           "| metric | dir | universe | h | train mean | test mean | t | t (non-overlap) | "
           "periods + | up | down | IC | long leg | short leg | verdict |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in res.itertuples():
        out.append(
            f"| {r.metric} | {'+' if r.orient > 0 else '-'} | {r.universe} | {r.h} | "
            f"{r.train_mean:+.2%} | {r.test_mean:+.2%} | {r.t:.2f} | {r.t_nonoverlap:.2f} | "
            f"{r.positive_periods}/5 | {r.up_mean:+.2%} | {r.down_mean:+.2%} | {r.ic:+.3f} | "
            f"{r.long_mean:+.2%} | {r.short_mean:+.2%} | "
            f"{'PASS' if r.passed else 'fail: ' + r.reasons} |")
    return "\n".join(out) + "\n\n" + sanity_md


def run(data_dir: str, limit: int | None = None, out_dir: str | None = None) -> pd.DataFrame:
    t0 = time.time()
    store = BarStore(data_dir)
    allbars = store._read_table("bars")
    cov = sessions.session_coverage(allbars)
    del allbars
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index.tolist())
    end = days[-1]
    secs = store._read_table("securities")
    common = set(secs.loc[secs["type"] == "common", "ticker"])
    tickers = sorted(t for t in store._ensure_bars_index() if t in common)
    if limit:
        tickers = tickers[:limit]
    log.info("loading adjusted bars for %d tickers %s..%s", len(tickers), LOAD_START, end)
    bars = load_adjusted_bars(store, tickers, LOAD_START, end, sessions=set(days))
    bench = load_benchmark(store, LOAD_START, end, sessions=set(days))
    regime = market_regime(bench)
    sv_store = finra.ShortVolumeStore(data_dir)
    sv = FP.load_short_volume(sv_store, tickers)
    si_all = finra.ShortInterestStore(data_dir).load()
    si = FP.load_short_interest(si_all, tickers)
    shares = share_counts(secs)
    log.info("building flow panel (%d bars, %d tickers with short volume)", len(bars), len(sv))
    panel = FP.build(bars, sv, si, shares, HORIZONS, keep_from=EVAL_START)
    log.info("panel %d rows, %d dates (%.0fs)", len(panel), panel["date"].nunique(), time.time() - t0)
    for h in HORIZONS:
        panel[f"w_fwd_{h}"] = E.winsorize_by_date(panel, f"fwd_{h}d").astype("float32")

    rows = []
    for uni, sub in (("all", panel), ("large", panel[panel["large"]])):
        for metric in P.METRICS:
            orient = P.ORIENTATION[metric]
            ds = E.date_series(sub, metric, orient, HORIZONS)
            if ds.empty:
                continue
            for h in HORIZONS:
                a = E.assess(ds[f"spread_{h}"], h, regime, train_end(metric))
                te = ds.index > train_end(metric)
                rows.append(dict(metric=metric, orient=orient, universe=uni, h=h, **a,
                                 ic=float(ds.loc[te, f"ic_{h}"].mean()),
                                 long_mean=float(ds.loc[te, f"long_{h}"].mean()),
                                 short_mean=float(ds.loc[te, f"short_{h}"].mean())))
            log.info("%s %s done (%.0fs)", uni, metric, time.time() - t0)
    res = pd.DataFrame(rows)
    run_date = end
    out_dir = out_dir or os.path.join(data_dir, "flow", "runs")
    os.makedirs(out_dir, exist_ok=True)
    res.to_parquet(os.path.join(out_dir, f"{run_date}.parquet"), index=False)
    sv_days = sv_store.days()
    si_av = si_all["available_from"].dropna() if not si_all.empty else pd.Series(dtype=str)
    meta = dict(run_date=run_date, first=str(panel["date"].min()), last=str(panel["date"].max()),
                rows=len(panel), tickers=int(panel["ticker"].nunique()),
                sv_first=(sv_days or ["-"])[0], sv_last=(sv_days or ["-"])[-1],
                si_first=si_av.min() if len(si_av) else "-", si_last=si_av.max() if len(si_av) else "-")
    md = render(res, meta, sanity(bars, panel))
    path = os.path.join(out_dir, f"{run_date}.md")
    with open(path, "w") as f:
        f.write(md)
    log.info("wrote %s — %d of %d pass (%.0fs)", path, int(res["passed"].sum()), len(res),
             time.time() - t0)
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--limit", type=int)
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    run(data_dir, a.limit)
    return 0


if __name__ == "__main__":
    sys.exit(main())

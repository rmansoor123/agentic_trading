# scripts/run_offexchange_eval.py
"""Evaluate the FINRA off-exchange metrics (flow-sources spec §4, pre-registered).

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_offexchange_eval.py [--limit N]

Same machinery and pass bar as scripts/run_flow_eval.py: quintile spread per date,
horizons 5/21/63, all stocks and $2B+. Train <= 2023-12-31, test 2024 onward (FINRA's API
keeps ~5 years). No API calls. Writes data/flow/runs/<date>_offexchange.md / .parquet.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pandas as pd                                               # noqa: E402

from barstore import sessions                                    # noqa: E402
from barstore.flow import evaluate as E                          # noqa: E402
from barstore.flow import offexchange as OX                      # noqa: E402
from barstore.flow import panel as FP                            # noqa: E402
from barstore.lab.panel import load_adjusted_bars, load_benchmark, market_regime   # noqa: E402
from barstore.lab.universes import share_counts                  # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("offexchange_eval")
HORIZONS = (5, 21, 63)
TRAIN_END = "2023-12-31"
LOAD_START = "2021-06-01"
EVAL_START = "2022-03-01"


def render(res: pd.DataFrame, meta: dict) -> str:
    L = [f"# Off-exchange flow evaluation — {meta['run_date']}", "",
         f"FINRA weekly ATS (dark pool) and non-ATS OTC (wholesaler) volume, weeks "
         f"{meta['first_week']}..{meta['last_week']}; panel {meta['first']}..{meta['last']}, "
         f"{meta['tickers']:,} tickers. Train <= {TRAIN_END}, test after. Pass = signal lab bar "
         "on test (t >= 3, >= 4/5 periods positive, up and down markets) and a positive train mean.", "",
         "| Metric | Dir | Universe | h | Train mean | Test mean | t | t (non-overlap) | Periods + | Up | Down | Pass | Reasons |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in res.itertuples():
        L.append(f"| {r.metric} | {r.orient:+d} | {r.universe} | {r.h} | {r.train_mean * 1e4:+.1f} bp | "
                 f"{r.test_mean * 1e4:+.1f} bp | {r.t:.2f} | {r.t_nonoverlap:.2f} | {r.positive_periods}/5 | "
                 f"{r.up_mean * 1e4:+.1f} | {r.down_mean * 1e4:+.1f} | {'PASS' if r.passed else ''} | {r.reasons} |")
    L += ["", f"{int(res['passed'].sum())} of {len(res)} pass."]
    return "\n".join(L)


def run(data_dir: str, limit: int | None = None) -> pd.DataFrame:
    t0 = time.time()
    ox = OX.OffExchangeStore(data_dir).load()
    if ox.empty:
        raise SystemExit("no off-exchange data — run scripts/ingest_offexchange.py first")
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
    bars = load_adjusted_bars(store, tickers, LOAD_START, end, sessions=set(days))
    bench = load_benchmark(store, LOAD_START, end, sessions=set(days))
    regime = market_regime(bench)
    panel = FP.build(bars, {}, {}, share_counts(secs), HORIZONS, keep_from=EVAL_START, metrics=())
    wm = OX.weekly_metrics(OX.weekly_shares(ox[ox["ticker"].isin(set(tickers))], bars))
    panel = OX.attach(panel, wm)
    log.info("panel %d rows, %d dates (%.0fs)", len(panel), panel["date"].nunique(), time.time() - t0)
    for h in HORIZONS:
        panel[f"w_fwd_{h}"] = E.winsorize_by_date(panel, f"fwd_{h}d").astype("float32")
    rows = []
    for uni, sub in (("all", panel), ("large", panel[panel["large"]])):
        for metric, orient in OX.METRICS.items():
            ds = E.date_series(sub, metric, orient, HORIZONS)
            if ds.empty:
                continue
            for h in HORIZONS:
                a = E.assess(ds[f"spread_{h}"], h, regime, TRAIN_END)
                rows.append(dict(metric=metric, orient=orient, universe=uni, h=h, **a))
    res = pd.DataFrame(rows)
    out = os.path.join(data_dir, "flow", "runs")
    os.makedirs(out, exist_ok=True)
    res.to_parquet(os.path.join(out, f"{end}_offexchange.parquet"), index=False)
    meta = dict(run_date=end, first=str(panel["date"].min()), last=str(panel["date"].max()),
                tickers=int(panel["ticker"].nunique()), first_week=ox["week_start"].min(),
                last_week=ox["week_start"].max())
    md = render(res, meta)
    with open(os.path.join(out, f"{end}_offexchange.md"), "w") as f:
        f.write(md)
    log.info("%d of %d pass (%.0fs)", int(res["passed"].sum()), len(res), time.time() - t0)
    print(md)
    return res


def main() -> int:
    logging.basicConfig(format="%(asctime)s %(message)s", level=logging.INFO)
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")), a.limit)
    return 0


if __name__ == "__main__":
    sys.exit(main())

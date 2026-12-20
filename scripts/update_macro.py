# scripts/update_macro.py
"""Market View data (spec docs/superpowers/specs/2026-12-19-market-view-design.md, A).

    update_macro.py series            # refetch every macro series (FRED, EODHD fallback)
    update_macro.py market --full     # breadth + industry indexes from 1990 (weekly, ~5 min)
    update_macro.py market            # recompute the last 260 sessions (nightly)
    update_macro.py positioning       # SqueezeMetrics DIX/GEX + CFTC E-mini positioning (free)
    update_macro.py all               # series + positioning + market (nightly)

Writes data/macro/series.parquet, breadth.parquet, industries.parquet. Uses no EODHD calls
unless a FRED series is unavailable and has an EODHD fallback (1 call each).
"""
from __future__ import annotations

import logging
import os
import sys
import time

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore import sessions                                      # noqa: E402
from barstore.lab.panel import load_adjusted_bars                  # noqa: E402
from barstore.lab.universes import share_counts                    # noqa: E402
from barstore.macro import market, positioning, series             # noqa: E402
from barstore.store.barstore import BarStore                       # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("update_macro")
FULL_START = "1989-01-01"          # a year of warm-up before 1990
RECENT_LOAD = 520                  # sessions loaded by the nightly update
RECENT_KEEP = 260                  # sessions it rewrites
CHUNK = 400


def _write(df: pd.DataFrame, path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    df.to_parquet(tmp, index=False)
    os.replace(tmp, path)


def build_market(data_dir: str, full: bool = False, progress=log.info) -> dict:
    t0 = time.time()
    store = BarStore(data_dir)
    bars_all = store._read_table("bars")
    cov = sessions.session_coverage(bars_all)
    del bars_all
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index.tolist())
    end = days[-1]
    if full:
        start, keep_from = FULL_START, "1990-01-01"
    else:
        start = days[max(0, len(days) - RECENT_LOAD)]
        keep_from = days[max(0, len(days) - RECENT_KEEP)]
    secs = store._read_table("securities")
    common = set(secs.loc[secs["type"] == "common", "ticker"])
    tickers = sorted(t for t in store._ensure_bars_index() if t in common)
    groups = market.group_map(secs)
    shares = share_counts(secs)
    b_parts, i_parts = [], []
    for i in range(0, len(tickers), CHUNK):
        chunk = tickers[i:i + CHUNK]
        bars = load_adjusted_bars(store, chunk, start, end, sessions=set(days))
        if bars.empty:
            continue
        b_parts.append(market.breadth_sums(bars))
        i_parts.append(market.industry_sums(bars, groups, shares))
        progress(f"  {min(i + CHUNK, len(tickers))}/{len(tickers)} tickers "
                 f"({time.time() - t0:.0f}s)")
    breadth = market.finish_breadth(pd.concat(b_parts))
    breadth = breadth[breadth["date"] >= keep_from]
    sums = pd.concat(i_parts).groupby(level=[0, 1, 2]).sum().reset_index()
    sums = sums[sums["date"] >= keep_from]

    bpath = os.path.join(data_dir, "macro", "breadth.parquet")
    ipath = os.path.join(data_dir, "macro", "industries.parquet")
    if not full and os.path.exists(bpath) and os.path.exists(ipath):
        old_b = pd.read_parquet(bpath)
        breadth = pd.concat([old_b[old_b["date"] < keep_from], breadth], ignore_index=True)
        old_i = pd.read_parquet(ipath, columns=["level", "group", "date", *market.IND_SUMS])
        sums = pd.concat([old_i[old_i["date"] < keep_from], sums], ignore_index=True)
    inds = market.finish_industries(sums.set_index(["level", "group", "date"]))
    _write(breadth.sort_values("date").reset_index(drop=True), bpath)
    _write(inds, ipath)
    progress(f"breadth {breadth['date'].min()}..{breadth['date'].max()} ({len(breadth)} days); "
             f"industries {inds['group'].nunique()} groups, {len(inds):,} rows "
             f"({time.time() - t0:.0f}s)")
    return {"breadth_days": len(breadth), "industry_rows": len(inds)}


def main(argv: list[str]) -> int:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    cmd = argv[1] if len(argv) > 1 else "all"
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    ok = True
    if cmd in ("series", "all"):
        rep = series.update_all(data_dir, os.environ.get("EODHD_API_TOKEN"),
                                os.environ.get("FRED_API_KEY") or None)
        failed = [k for k, v in rep.items() if v.startswith("FAILED")]
        if failed:
            log.warning("series not refreshed (stored copy kept): %s", ", ".join(failed))
    if cmd in ("positioning", "all"):
        import requests
        sess = requests.Session()
        frames = []
        for name, fn in (("DIX/GEX", positioning.fetch_dix), ("CFTC TFF", positioning.fetch_tff)):
            try:
                df = fn(sess)
                frames.append(df)
                log.info("%s: %d rows through %s", name, len(df), df["date"].max())
            except Exception as e:                 # noqa: BLE001 — keep the stored copy
                log.warning("%s failed (stored copy kept): %s", name, e)
        if frames:
            series.SeriesStore(data_dir).replace(frames)
    if cmd in ("market", "all"):
        try:
            build_market(data_dir, full="--full" in argv)
        except Exception:                          # noqa: BLE001
            log.exception("market breadth/industries failed")
            ok = False
    if cmd not in ("series", "positioning", "market", "all"):
        print(__doc__)
        return 2
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))

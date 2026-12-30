# scripts/run_persistence_study.py
"""Do the stocks that kept lifting or dragging SPY go on the same way? Today's S&P 500 members since
2014, every 5th session: the average return of the ten largest over the next 5 and 10 sessions, from the next open, less the average member's.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_persistence_study.py
"""
from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "src"), os.path.join(ROOT, "webapp", "backend")]

import numpy as np                                                # noqa: E402
import pandas as pd                                               # noqa: E402

from barstore import market_map as mm                             # noqa: E402
from barstore.lab import fast_bars                                # noqa: E402
from market_service import MarketService                         # noqa: E402

HOLDS, STEP, WARM, WINDOWS = (5, 10), 5, 505, (5, 10, 21, 63, 126)


STEADY, MIN_POINTS = 0.55, 0.0001          # the same way in 55% of the bars, and at least 0.01 points in all


def blocks(n: int) -> int:
    """Sessions to a bar: days up to 3 months, weeks up to a year, then months."""
    return 1 if n <= 63 else 5 if n <= 252 else 21


def steady(part: pd.DataFrame, index: pd.Series, n: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Over the last `n` sessions, for each column of `part` (dates x names, points for the fund): side (1 or -1 when it went the way of its
    total in at least STEADY of the bars, else 0), points, hits and bars; and the bars themselves. Points count on what the fund had grown to."""
    grown = (1 + index.tail(n)).cumprod()
    p = part.tail(n).mul(grown.shift(1).fillna(1.0), axis=0)
    size = blocks(n)
    bar = p.groupby((np.arange(len(p)) - len(p)) // size).sum(min_count=1)          # counted back from the last session
    points = bar.sum(min_count=1)
    seen = bar.notna().sum()
    hits = (bar.mul(np.sign(points), axis=1) > 0).sum()
    side = np.sign(points).where((hits >= STEADY * seen) & (points.abs() >= MIN_POINTS) & (seen == len(bar)), 0.0).fillna(0.0)
    return pd.DataFrame({"side": side.astype(int), "points": points, "hits": hits, "bars": seen}), bar


def work(job):
    part, index, ends, ahead = job
    rows = []
    for i in ends:
        for n in WINDOWS:
            d, _ = steady(part.iloc[i - n + 1:i + 1], index.iloc[i - n + 1:i + 1], n)
            for side, name in ((1, "lifting"), (-1, "dragging")):
                names = d[d["side"] == side]["points"].abs().nlargest(10).index
                if len(names):
                    rows.append({"date": part.index[i], "window": n, "side": name, "n": len(names), **{h: ahead[h].iloc[i].reindex(names).mean() for h in HOLDS}})
    return rows


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    svc = MarketService(data_dir)
    days = [d for d in svc._session_dates() if d >= "2011-12-01"]
    snaps, _, latest = svc._snapshots(set(svc.store._ensure_bars_index()))
    w = fast_bars.tables(data_dir, [*latest.index, "SPY"], days[0], days[-1], days, true_dividends=True)
    c, o = w["close"], w["open"]
    names = [t for t in latest.index if t in c]
    att = mm.attribute_with_snapshots(c[names], {max(snaps): snaps[max(snaps)]})
    part, index = att.by_stock.where(c[names].notna().reindex(att.by_stock.index)), c["SPY"].pct_change(fill_method=None).reindex(att.by_stock.index).fillna(0.0)
    ahead = {}
    for h in HOLDS:
        f = (c[names].shift(-h) / o[names].shift(-1) - 1).clip(-0.5, 0.5)
        ahead[h] = f.sub(f.mean(axis=1), axis=0).reindex(part.index)
    ends = list(range(WARM, len(part) - max(HOLDS), STEP))
    jobs = [(part, index, ends[k::6], ahead) for k in range(6)]
    with ProcessPoolExecutor(6) as ex:
        d = pd.DataFrame([r for x in ex.map(work, jobs) for r in x]).sort_values("date")
    out = []
    for (window, side), g in d.groupby(["window", "side"]):
        for h in HOLDS:
            x = g[h].dropna()
            out.append({"window": window, "side": side, "hold": h, "dates": len(x), "names": float(g["n"].mean()), "mean": float(x.mean()), "t": float(x.mean() / x.std() * np.sqrt(len(x) * STEP / max(h, STEP))),
                        "won": float((x > 0).mean()), "early": float(x[g["date"] < "2020"].mean()), "late": float(x[g["date"] >= "2020"].mean())})
    print(pd.DataFrame(out).round(4).to_string())
    with open(os.path.join(data_dir, "lab", "runs", f"{days[-1]}_persistence.json"), "w") as f:
        json.dump({"end": days[-1], "start": d["date"].min(), "tests": out}, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())

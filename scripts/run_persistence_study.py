# scripts/run_persistence_study.py
"""Do the names of the persistence view (webapp/backend/market_service.lasting) go on the same way? Today's S&P 500 members since 2014,
every 5th session: the average return of each kind over the next 5 and 10 sessions, from the next open, less the average member's.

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
from market_service import LASTING, MarketService, lasting        # noqa: E402

HOLDS, STEP, WARM = (5, 10), 5, 505


def work(job):
    part, rets, index, ends, ahead, by = job
    rows = []
    for i in ends:
        p, r, x = (t.iloc[i - WARM + 1:i + 1] for t in (part, rets, index))
        year = int((p.index.str[:4] == p.index[-1][:4]).sum())
        spans = {w: n or year for w, n in LASTING.items()}
        for side, got in lasting(p, r, x, spans, by).items():
            for kind in ("steady", "turned", "new"):
                names = [g["ticker"] for g in got if g["kind"] == kind]
                if names:
                    rows.append({"date": p.index[-1], "by": by, "side": side, "kind": kind, "n": len(names), **{h: ahead[h].iloc[i].reindex(names).mean() for h in HOLDS}})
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
    part, rets, index = att.by_stock, att.returns.where(c[names].notna().reindex(att.returns.index)), c["SPY"].pct_change(fill_method=None).reindex(att.by_stock.index).fillna(0.0)
    ahead = {}
    for h in HOLDS:
        f = (c[names].shift(-h) / o[names].shift(-1) - 1).clip(-0.5, 0.5)
        ahead[h] = f.sub(f.mean(axis=1), axis=0).reindex(part.index)
    ends = list(range(WARM, len(part) - max(HOLDS), STEP))
    jobs = [(part, rets, index, ends[k::3], ahead, by) for by in ("impact", "return") for k in range(3)]
    with ProcessPoolExecutor(6) as ex:
        d = pd.DataFrame([r for x in ex.map(work, jobs) for r in x]).sort_values("date")
    out = []
    for (by, side, kind), g in d.groupby(["by", "side", "kind"]):
        for h in HOLDS:
            x = g[h].dropna()
            out.append({"by": by, "side": side, "kind": kind, "hold": h, "dates": len(x), "names": float(g["n"].mean()), "mean": float(x.mean()), "t": float(x.mean() / x.std() * np.sqrt(len(x) * STEP / max(h, STEP))),
                        "won": float((x > 0).mean()), "early": float(x[g["date"] < "2020"].mean()), "late": float(x[g["date"] >= "2020"].mean())})
    print(pd.DataFrame(out).round(4).to_string())
    with open(os.path.join(data_dir, "lab", "runs", f"{days[-1]}_persistence.json"), "w") as f:
        json.dump({"end": days[-1], "start": d["date"].min(), "tests": out}, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())

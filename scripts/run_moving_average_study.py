# scripts/run_moving_average_study.py
"""Moving-average setups and reversals: spec docs/superpowers/specs/2026-12-26-moving-averages-design.md

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_moving_average_study.py --part setups|turns [--from 2003-01-01 --to 2013-12-31 --only buy/dip/time]

Writes data/lab/runs/<last session>_moving_averages_<part>[_<from>].json."""
from __future__ import annotations

import argparse
import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_trade_plan_study as R                                  # noqa: E402
from barstore import averages as A                                # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", choices=["setups", "turns"], required=True)
    ap.add_argument("--from", dest="start", default="2014-01-01")
    ap.add_argument("--to", dest="end", default="2026-12-31")
    ap.add_argument("--only", nargs="*", help="tests to run, as printed")
    a = ap.parse_args()
    w, spy = R.load(f"{int(a.start[:4]) - 2}-06-01", a.end)
    ok = R.P.eligible(w)
    ok &= (ok.index >= a.start)[:, None]
    regime, atr, avg = R.market_regime(spy.reset_index()), R.P.atr(w), R.P.average_paths(w, ok, 63)
    acts = R.B.split_dates(pd.read_parquet(os.path.join(R.DATA, "corporate_actions.parquet")))
    sig = A.setups(w, ok) if a.part == "setups" else A.turns(w, ok)
    out = {"from": a.start, "end": str(ok.index[-1]), "tests": {}}
    for (name, side), s in sig.items():
        for plan, p in R.P.PLANS.items():
            key = f"{'buy' if side > 0 else 'short'}/{name}/{plan}"
            if (a.part == "turns" and plan != "time") or (a.only and key not in a.only):
                continue
            x = R.drop_bad(R.P.simulate(w, s, atr, side, **p), w, acts)
            r = out["tests"][key] = R.result(x, side, p["days"], spy, avg, regime)
            print(f"{key:28s} n{r['n']:8,d} ret {r['ret']:+.2%} spy {r['vs_spy']:+.2%} avg {r['vs_average']:+.2%} win {r['win']:.0%} t {r['t']:+.1f} {r['periods']}/5 up {r['up']:+.2%} dn {r['down']:+.2%} "
                  f"halves {r['halves'][0]:+.2%} {r['halves'][1]:+.2%} worst {r['worst']:+.0%} {'PASS' if r['passed'] else ''}", flush=True)
    if not a.only:
        tail = "" if a.start == "2014-01-01" else f"_{a.start[:4]}"
        with open(os.path.join(R.DATA, "lab", "runs", f"{out['end']}_moving_averages_{a.part}{tail}.json"), "w") as f:
            json.dump(out, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())

# scripts/run_themes_study.py
"""What marks a theme before it leads, and what a fund's launch says: spec docs/superpowers/specs/2026-12-26-themes-design.md

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_themes_study.py

Writes data/lab/runs/<last session>_themes.json."""
from __future__ import annotations

import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from barstore import themes as T                                  # noqa: E402
from barstore.lab import fast_bars                                # noqa: E402


def load(data_dir: str):
    """(theme fund closes with dividends, dollars traded, SPY, first real day of each fund)."""
    days = sorted(pd.read_parquet(os.path.join(data_dir, "bars.parquet"), columns=["date"], filters=[("ticker", "==", "SPY"), ("date", ">=", "1998-12-01")])["date"].astype(str).unique())
    funds = [t.fund for t in T.THEMES if t.fund and t.fund != "BTC"]
    w = fast_bars.tables(data_dir, [*funds, "SPY"], days[0], days[-1], days, true_dividends=True)
    c = w["close"]
    for t in T.THEMES:
        if t.since:
            c.loc[c.index < t.since, t.fund] = float("nan")
    money = (w["raw_close"] * w["volume"]).where(c.notna())
    funds = [f for f in funds if f in c]
    return c[funds].ffill(limit=3), money[funds], c["SPY"], {f: str(c[f].first_valid_index()) for f in funds}


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", "data")
    c, money, spy, first = load(data_dir)
    out = {"end": str(c.index[-1]), "funds": len(c.columns), "tests": T.tests(c, money, spy), "launches": T.launches(c, {f: d for f, d in first.items() if d > "1999-01-05"}, spy)}
    for r in out["tests"]:
        print(f"{r['reading']:9s} {r['end']:6s} {r['months']:2d}m n{r['n']:4d} vs average {r['vs_average']:+.1%} vs SPY {r['vs_spy']:+.1%} right {r['win']:.0%} t {r['t']:+.1f} halves {r['halves'][0]:+.1%} {r['halves'][1]:+.1%} {'PASS' if r['passed'] else ''}")
    for r in out["launches"]:
        print(r)
    with open(os.path.join(data_dir, "lab", "runs", f"{out['end']}_themes.json"), "w") as f:
        json.dump(out, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())

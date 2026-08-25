"""Calibrate setup thresholds against history.

Sweeps one gate at a time over the gated universe and reports what actually happened
to names that passed, in R-multiples. Prints a report; does NOT edit config — the
numbers are a decision, not an automatic update.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/calibrate_setups.py [years]
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pandas as pd                                              # noqa: E402

from barstore.calibration import (build_panel, attach_forward_returns,   # noqa: E402
                                  sweep, baseline, evaluate)
from barstore.store.barstore import BarStore                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _fmt(rows, label):
    print(f"\n  {label}")
    print(f"    {'thresh':>8} {'n':>7} {'dates':>6} {'hit%':>6} {'avgR':>7} {'medR':>7} {'expR':>7}")
    for r in rows:
        print(f"    {r.threshold:8.2f} {r.n:7d} {r.n_dates:6d} "
              f"{r.hit_rate * 100:5.1f}% {r.avg_R:+7.3f} {r.median_R:+7.3f} "
              f"{r.expectancy_R:+7.3f}")


def main() -> int:
    years = float(sys.argv[1]) if len(sys.argv) > 1 else 5.0
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    store = BarStore(data_dir)
    t0 = time.time()

    secs = store._read_table("securities")
    metrics = pd.read_parquet(os.path.join(data_dir, "metrics.parquet"))
    universe = set(metrics["ticker"])            # already gated: common, liquid, priced
    print(f"universe: {len(universe)} gated names")

    bars = store._read_table("bars")
    bars = bars[bars["ticker"].isin(universe)]
    cutoff = sorted(bars["date"].unique())[-int(years * 252):][0]
    bars = bars[bars["date"] >= cutoff]
    print(f"history:  {cutoff} .. {bars['date'].max()} ({years:.0f}y)")

    print("building panel...")
    panel = attach_forward_returns(build_panel(bars), horizons=(3, 5, 10, 21, 63))
    panel = panel.dropna(subset=["atr_pct", "ma200", "rsi"])
    print(f"panel:    {len(panel):,} ticker-days, {panel['date'].nunique():,} dates "
          f"({time.time() - t0:.0f}s)")

    # ---- bucket 3: pullback in uptrend ---------------------------------
    print("\n" + "=" * 74)
    print("BUCKET 3 — pullback_in_uptrend (3-10 days, fwd_5d, stop 2.0 ATR)")
    print("=" * 74)
    FWD, STOP = "fwd_5d", 2.0
    b = baseline(panel, FWD, STOP)
    print(f"\n  BASELINE (whole universe): n={b.n:,} dates={b.n_dates} "
          f"hit={b.hit_rate * 100:.1f}% avgR={b.avg_R:+.3f} medR={b.median_R:+.3f} expR={b.expectancy_R:+.3f}")
    print("  Any gate must beat this to be worth having.")

    trend = (panel["close"] > panel["ma200"]) & (panel["ma_cross"] > 0)
    t_row = evaluate(panel[trend], FWD, STOP)
    print(f"\n  + trend filter only: n={t_row.n:,} hit={t_row.hit_rate * 100:.1f}% "
          f"avgR={t_row.avg_R:+.3f} medR={t_row.median_R:+.3f} expR={t_row.expectancy_R:+.3f}")

    pull = trend & panel["pullback_20d"].between(-0.12, -0.03)
    _fmt(sweep(panel, trend, "pullback_20d",
               [-0.01, -0.02, -0.03, -0.05, -0.08, -0.12], "le", FWD, STOP),
         "pullback depth (<= threshold, i.e. at least this deep)")
    _fmt(sweep(panel, pull, "volume_dryup", [0.6, 0.7, 0.8, 0.9, 1.0, 1.2], "le", FWD, STOP),
         "volume_dryup (<= threshold)")
    _fmt(sweep(panel, pull, "range_contraction", [0.5, 0.7, 0.85, 0.95, 1.1], "le", FWD, STOP),
         "range_contraction (<= threshold)")
    _fmt(sweep(panel, pull, "rsi", [35, 40, 45, 50, 55, 60, 70], "le", FWD, STOP),
         "rsi ceiling (<= threshold)")

    # ---- bucket 2: oversold bounce -------------------------------------
    print("\n" + "=" * 74)
    print("BUCKET 2 — oversold_bounce (1-3 days, fwd_3d, stop 1.0 ATR)")
    print("=" * 74)
    FWD2, STOP2 = "fwd_3d", 1.0
    b2 = baseline(panel, FWD2, STOP2)
    print(f"\n  BASELINE: n={b2.n:,} hit={b2.hit_rate * 100:.1f}% "
          f"avgR={b2.avg_R:+.3f} medR={b2.median_R:+.3f} expR={b2.expectancy_R:+.3f}")
    _fmt(sweep(panel, trend, "ret_3d", [-0.01, -0.03, -0.05, -0.08, -0.12], "le", FWD2, STOP2),
         "3-day decline (<= threshold)")
    dip = trend & (panel["ret_3d"] <= -0.03)
    _fmt(sweep(panel, dip, "rsi", [25, 30, 35, 40, 45, 50], "le", FWD2, STOP2),
         "rsi (<= threshold), given a 3%+ dip in an uptrend")
    _fmt(sweep(panel, dip, "clv", [-0.6, -0.4, -0.2, 0.0, 0.3], "le", FWD2, STOP2),
         "close location (<= threshold), given a 3%+ dip")

    # ---- bucket 4: momentum --------------------------------------------
    print("\n" + "=" * 74)
    print("BUCKET 4 — momentum_continuation (10-30 days, fwd_21d, stop 2.5 ATR)")
    print("=" * 74)
    FWD4, STOP4 = "fwd_21d", 2.5
    b4 = baseline(panel, FWD4, STOP4)
    print(f"\n  BASELINE: n={b4.n:,} hit={b4.hit_rate * 100:.1f}% "
          f"avgR={b4.avg_R:+.3f} medR={b4.median_R:+.3f} expR={b4.expectancy_R:+.3f}")
    _fmt(sweep(panel, trend, "pct_52w", [0.5, 0.7, 0.8, 0.9, 0.95], "ge", FWD4, STOP4),
         "pct_52w (>= threshold)")
    _fmt(sweep(panel, trend, "pullback_20d", [-0.15, -0.10, -0.05, -0.02], "ge", FWD4, STOP4),
         "pullback shallower than (>= threshold)")

    print(f"\ndone in {time.time() - t0:.0f}s")
    print("\nNOTE: same-day observations are not independent — judge significance by")
    print("`dates`, not `n`. A gate that only helps in one regime will look good here.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

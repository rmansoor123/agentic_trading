"""Out-of-sample validation of setup thresholds — purged walk-forward.

Answers the question today's in-sample sweep could not: does a threshold chosen on
past data still work on data it has never seen?

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/validate_setups.py [years]
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pandas as pd                                         # noqa: E402

from barstore.calibration import build_panel, attach_forward_returns, evaluate  # noqa: E402
from barstore.store.barstore import BarStore                # noqa: E402
from barstore.walkforward import walk_forward               # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _report(res, label, in_sample_choice):
    print(f"\n  {label}")
    if res.n_folds == 0:
        print("    not enough history for a purged split")
        return
    print(f"    {'fold':>4} {'train->':>10} {'test window':>22} {'chose':>7} "
          f"{'IS expR':>8} {'OOS expR':>9}")
    for i, f in enumerate(res.folds, 1):
        oos = f"{f.test_score:+.4f}" if f.test_score is not None else "     n/a"
        print(f"    {i:>4} {f.train_end:>10} {f.test_start} .. {f.test_end} "
              f"{f.chosen:7.2f} {f.train_score:+8.4f} {oos:>9}")
    chosen = res.chosen_values
    spread = (max(chosen) - min(chosen)) if chosen else 0
    print(f"    OOS mean {res.oos_mean:+.4f} | positive in {res.oos_positive_folds}"
          f"/{res.n_folds} folds | thresholds chosen {sorted(set(chosen))} "
          f"(spread {spread:g})")
    verdict = ("SURVIVES" if (res.oos_mean or 0) > 0
               and res.oos_positive_folds >= (res.n_folds + 1) // 2 else "DOES NOT SURVIVE")
    print(f"    in-sample pick was {in_sample_choice} -> {verdict} out of sample")
    if res.stability is not None:
        shape = "plateau" if abs(res.stability) < 0.15 else "SPIKE (likely noise)"
        print(f"    optimum shape: {shape} ({res.stability:+.2f} vs neighbours)")


def main() -> int:
    years = float(sys.argv[1]) if len(sys.argv) > 1 else 5.0
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    store = BarStore(data_dir)
    t0 = time.time()

    metrics = pd.read_parquet(os.path.join(data_dir, "metrics.parquet"))
    bars = store._read_table("bars")
    bars = bars[bars["ticker"].isin(set(metrics["ticker"]))]
    cutoff = sorted(bars["date"].unique())[-int(years * 252):][0]
    bars = bars[bars["date"] >= cutoff]

    panel = attach_forward_returns(build_panel(bars), horizons=(3, 5, 21))
    panel = panel.dropna(subset=["atr_pct", "ma200", "rsi"]).reset_index(drop=True)
    print(f"panel: {len(panel):,} ticker-days, {panel['date'].nunique():,} dates "
          f"({time.time() - t0:.0f}s)")
    print("purge 21d + embargo 5d between train and test, 5 expanding folds\n")

    trend = (panel["close"] > panel["ma200"]) & (panel["ma_cross"] > 0)
    pull = trend & panel["pullback_20d"].between(-0.12, -0.03)

    print("=" * 78)
    print("BUCKET 3 — pullback_in_uptrend (fwd_5d, stop 2.0 ATR)")
    print("=" * 78)
    s5 = lambda d: (lambda r: r.expectancy_R if r else None)(evaluate(d, "fwd_5d", 2.0))
    _report(walk_forward(panel, pull, "volume_dryup", [0.6, 0.7, 0.8, 0.9, 1.0, 1.2],
                         "le", s5, purge_days=5), "volume_dryup", "0.65")
    _report(walk_forward(panel, pull, "range_contraction", [0.5, 0.7, 0.85, 0.95, 1.1],
                         "le", s5, purge_days=5), "range_contraction", "0.70")
    _report(walk_forward(panel, pull, "rsi", [35, 40, 45, 50, 55, 60, 70],
                         "le", s5, purge_days=5), "rsi ceiling", "65 (widened)")

    print("\n" + "=" * 78)
    print("BUCKET 2 — oversold_bounce (fwd_3d, stop 1.0 ATR)")
    print("=" * 78)
    s3 = lambda d: (lambda r: r.expectancy_R if r else None)(evaluate(d, "fwd_3d", 1.0))
    dip = trend & (panel["ret_3d"] <= -0.03)
    _report(walk_forward(panel, trend, "ret_3d", [-0.01, -0.03, -0.05, -0.08, -0.12],
                         "le", s3, purge_days=3), "3-day decline", "-0.05")
    _report(walk_forward(panel, dip, "rsi", [25, 30, 35, 40, 45, 50],
                         "le", s3, purge_days=3), "rsi", "30")

    print("\n" + "=" * 78)
    print("BUCKET 4 — momentum_continuation (fwd_21d, stop 2.5 ATR)")
    print("=" * 78)
    s21 = lambda d: (lambda r: r.expectancy_R if r else None)(evaluate(d, "fwd_21d", 2.5))
    _report(walk_forward(panel, trend, "pct_52w", [0.5, 0.7, 0.8, 0.9, 0.95],
                         "ge", s21, purge_days=21), "pct_52w", "0.85 (in base_breakout)")

    print(f"\ndone in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Does neutralisation improve factor IC, and is any factor regime-dependent?

Two questions the raw IC table could not answer:
  1. Are our factors weak, or merely contaminated by sector/size/beta exposure?
  2. Does a factor with ~zero average IC actually work in one regime and fail in another?

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/evaluate_factors_neutral.py [years]
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import numpy as np                                            # noqa: E402
import pandas as pd                                           # noqa: E402

from barstore.calibration import build_panel, attach_forward_returns  # noqa: E402
from barstore.factoreval import information_coefficient       # noqa: E402
from barstore.neutralize import (neutralize_panel, classify_regimes,  # noqa: E402
                                 attach_regimes)
from barstore.store.barstore import BarStore                  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FACTORS = ["ret_1d", "ret_3d", "ret_5d", "ret_10d", "rsi", "clv", "pullback_20d",
           "range_contraction", "volume_dryup", "pct_52w", "ma_cross", "atr_pct"]
HORIZONS = (5, 21)


def main() -> int:
    years = float(sys.argv[1]) if len(sys.argv) > 1 else 5.0
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    store = BarStore(data_dir)
    t0 = time.time()

    metrics = pd.read_parquet(os.path.join(data_dir, "metrics.parquet"))
    secs = store._read_table("securities")[["ticker", "sector", "market_cap"]]
    bars = store._read_table("bars")
    bars = bars[bars["ticker"].isin(set(metrics["ticker"]))]
    cutoff = sorted(bars["date"].unique())[-int(years * 252):][0]
    bars = bars[bars["date"] >= cutoff]

    panel = attach_forward_returns(build_panel(bars), horizons=HORIZONS)
    panel = panel.merge(secs, on="ticker", how="left")
    panel["log_mcap"] = np.log(panel["market_cap"].where(panel["market_cap"] > 0))
    panel = panel.dropna(subset=["atr_pct"]).reset_index(drop=True)
    print(f"panel: {len(panel):,} rows, {panel['date'].nunique():,} dates "
          f"({time.time() - t0:.0f}s)")

    print("neutralising sector + size (per date)...")
    panel = neutralize_panel(panel, FACTORS, size_col="log_mcap", beta_col=None)

    bench = store.benchmark("0000-01-01", "9999-12-31", as_of="9999-12-31")
    regimes = classify_regimes(bench)
    panel = attach_regimes(panel, regimes)
    counts = panel.drop_duplicates("date")["regime"].value_counts()
    print(f"regimes (trading days): {dict(counts)}\n")

    for h in HORIZONS:
        fwd = f"fwd_{h}d"
        print("=" * 88)
        print(f"QUESTION 1 — does neutralisation help?   (IC at {h} days)")
        print("=" * 88)
        print(f"  {'factor':<20}{'raw IC':>10}{'neutral IC':>12}{'change':>10}"
              f"{'raw ICIR':>10}{'neu ICIR':>10}")
        better = worse = 0
        for f in FACTORS:
            r = information_coefficient(panel, f, fwd)
            n = information_coefficient(panel, f + "_neu", fwd)
            if r is None or n is None:
                continue
            delta = abs(n.mean_ic) - abs(r.mean_ic)
            better += delta > 0
            worse += delta < 0
            print(f"  {f:<20}{r.mean_ic:>10.4f}{n.mean_ic:>12.4f}{delta:>+10.4f}"
                  f"{r.icir:>10.2f}{n.icir:>10.2f}")
        print(f"\n  neutralisation improved |IC| for {better} factors, hurt {worse}")

    print("\n" + "=" * 88)
    print("QUESTION 2 — is any factor regime-dependent?   (neutralised IC at 21 days)")
    print("=" * 88)
    regs = [r for r in panel["regime"].dropna().unique() if "unknown" not in r]
    print(f"  {'factor':<20}" + "".join(f"{r:>14}" for r in sorted(regs)) + f"{'spread':>10}")
    for f in FACTORS:
        cells, vals = [], []
        for r in sorted(regs):
            sub = panel[panel["regime"] == r]
            res = information_coefficient(sub, f + "_neu", "fwd_21d")
            if res is None:
                cells.append(f"{'—':>14}")
            else:
                cells.append(f"{res.mean_ic:>14.4f}")
                vals.append(res.mean_ic)
        spread = (max(vals) - min(vals)) if len(vals) > 1 else float("nan")
        print(f"  {f:<20}" + "".join(cells) + f"{spread:>10.4f}")

    print("\n  A large spread means the factor is CONDITIONAL — an average IC near zero")
    print("  can hide a factor that works in one regime and fails in another.")
    print(f"\ndone in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Evaluate every metric: IC, decay by horizon, monotonicity, and redundancy.

Answers which of the 51 metrics carry information, at which horizon, and which are
duplicates. Prints a report; changes nothing.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/evaluate_factors.py [years]
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pandas as pd                                          # noqa: E402

from barstore.calibration import (build_panel, attach_forward_returns,   # noqa: E402
                                  add_professional, PROFESSIONAL_FACTORS)
from barstore.factoreval import (information_coefficient, decay_curve,  # noqa: E402
                                 quantile_returns, factor_correlation,
                                 redundant_groups)
from barstore.scoring.horizon_models import MODEL_SPECS       # noqa: E402
from barstore.store.barstore import BarStore                  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HORIZONS = (1, 5, 21, 63)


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

    bench = store.benchmark("0000-01-01", "9999-12-31", as_of="9999-12-31")
    panel = attach_forward_returns(add_professional(build_panel(bars), bench),
                                   horizons=HORIZONS)
    panel = panel.dropna(subset=["atr_pct"]).reset_index(drop=True)
    print(f"panel: {len(panel):,} ticker-days, {panel['date'].nunique():,} dates "
          f"({time.time() - t0:.0f}s)\n")

    # price-derived factors present in the historical panel
    legacy = ("ret_1d", "ret_2d", "ret_3d", "ret_5d", "ret_10d",
              "rsi", "clv", "pullback_20d", "range_contraction",
              "volume_dryup", "pct_52w", "ma_cross", "atr_pct")
    factors = [c for c in legacy + PROFESSIONAL_FACTORS if c in panel.columns]
    new = [c for c in PROFESSIONAL_FACTORS if c in panel.columns]
    print(f"factors: {len(factors)} ({len(new)} newly added)\n")

    print("=" * 92)
    print("INFORMATION COEFFICIENT BY HORIZON   (realistic equity factor IC is 0.02-0.05)")
    print("=" * 92)
    print(f"  {'factor':<20} " + "".join(f"{'IC@'+str(h)+'d':>12}" for h in HORIZONS)
          + f"{'best':>8}{'ICIR':>8}{'hit%':>7}")
    decay = {}
    for f in factors:
        d = decay_curve(panel, f, HORIZONS)
        decay[f] = d
        if not d:
            continue
        best_h = max(d, key=lambda h: abs(d[h]))
        r = information_coefficient(panel, f, f"fwd_{best_h}d")
        cells = "".join(f"{d.get(h, float('nan')):>12.4f}" for h in HORIZONS)
        print(f"  {f:<20} {cells}{best_h:>7}d{r.icir:>8.2f}{r.hit_rate*100:>6.0f}%")

    print("\n" + "=" * 92)
    print("QUANTILE MONOTONICITY at each factor's best horizon")
    print("=" * 92)
    print(f"  {'factor':<20}{'h':>4}{'Q1':>9}{'Q2':>9}{'Q3':>9}{'Q4':>9}{'Q5':>9}"
          f"{'spread':>9}{'mono':>7}")
    for f in factors:
        if not decay.get(f):
            continue
        h = max(decay[f], key=lambda k: abs(decay[f][k]))
        q = quantile_returns(panel, f, f"fwd_{h}d")
        if q is None:
            continue
        bins = "".join(f"{v*100:>9.2f}" for v in q["bins"])
        print(f"  {f:<20}{h:>4}{bins}{q['spread']*100:>9.2f}{q['monotonicity']:>7.2f}")

    print("\n" + "=" * 92)
    print("FACTOR REDUNDANCY — average cross-sectional rank correlation")
    print("=" * 92)
    corr = factor_correlation(panel, factors)
    if not corr.empty:
        print("  " + "".join(f"{c[:9]:>10}" for c in corr.columns))
        for i in corr.index:
            print(f"  {i:<18}" + "".join(f"{corr.loc[i, c]:>10.2f}" for c in corr.columns))
        groups = redundant_groups(corr, 0.8)
        print(f"\n  redundant groups (|rho| >= 0.8): {groups or 'none'}")

    print("\n" + "=" * 92)
    print("BUCKET 5 MOMENTUM FAMILY — is it one signal counted many times?")
    print("=" * 92)
    fam = [f for f in ("ret_5d", "ret_10d", "pct_52w", "ma_cross", "pullback_20d")
           if f in panel.columns]
    c2 = factor_correlation(panel, fam)
    if not c2.empty:
        print("  " + "".join(f"{c[:11]:>13}" for c in c2.columns))
        for i in c2.index:
            print(f"  {i:<16}" + "".join(f"{c2.loc[i, c]:>13.2f}" for c in c2.columns))
        print(f"\n  redundant groups: {redundant_groups(c2, 0.8) or 'none'}")

    print(f"\ndone in {time.time() - t0:.0f}s")
    print("\nNOTE: t-stats are inflated by overlapping forward windows — consecutive ICs")
    print("are serially correlated. Use IC/ICIR for RANKING factors, not as p-values.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

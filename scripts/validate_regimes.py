"""Walk-forward validation of the regime-conditional orientation table.

The table currently in `regime_specs.py` was fitted on the same five years it encodes.
This asks the only question that matters: if you had measured regime ICs on data up to
some date and applied them afterwards, would the flips have helped?

Method, per fold:
  1. Measure each factor's IC by regime on the TRAIN window only.
  2. Derive an orientation table from that — flip only where the measured gap clears
     MIN_FLIP_IC, exactly as regime_specs does.
  3. On the TEST window, score each factor two ways: with its fixed base orientation,
     and with the train-derived regime orientation.
  4. Compare. A regime scheme that helps must beat the fixed sign out of sample.

Train and test are separated by a purge sized to the label horizon plus an embargo,
because forward returns overlap and adjacent windows leak.

Also reported: TABLE STABILITY — whether the folds agree on the direction of each flip.
A factor whose train-derived orientation differs fold to fold is not a conditional
signal, it is noise being re-fitted.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/validate_regimes.py [years]
"""
import os
import sys
import time
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import numpy as np                                            # noqa: E402
import pandas as pd                                           # noqa: E402

from barstore.calibration import build_panel, attach_forward_returns  # noqa: E402
from barstore.factoreval import information_coefficient       # noqa: E402
from barstore.neutralize import classify_regimes, attach_regimes      # noqa: E402
from barstore.scoring.regime_specs import MIN_FLIP_IC, REGIME_ORIENTATION  # noqa: E402
from barstore.store.barstore import BarStore                  # noqa: E402
from barstore.walkforward import make_folds                   # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FACTORS = ["atr_pct", "pct_52w", "pullback_20d", "ma_cross"]   # the flipped ones
FWD = "fwd_21d"
PURGE, EMBARGO = 21, 5


def derive_table(train: pd.DataFrame, factors) -> dict:
    """Orientation per (factor, regime) measured on the training window only.

    Mirrors regime_specs' rule: flip only where the spread across regimes clears
    MIN_FLIP_IC, otherwise keep the sign implied by the factor's overall IC.
    """
    table = {}
    for f in factors:
        by_regime, ics = {}, {}
        for regime, g in train.groupby("regime"):
            if "unknown" in str(regime):
                continue
            r = information_coefficient(g, f, FWD)
            if r is not None:
                ics[regime] = r.mean_ic
        if len(ics) < 2:
            continue
        if max(ics.values()) - min(ics.values()) < MIN_FLIP_IC:
            continue                                  # not enough evidence to flip
        for regime, ic in ics.items():
            by_regime[regime] = 1 if ic > 0 else -1
        table[f] = by_regime
    return table


def score_with(test: pd.DataFrame, factor: str, table: dict | None) -> float | None:
    """Mean IC on the test window, applying `table`'s orientation per regime.

    With no table this is the plain IC. With one, each regime's rows are signed by that
    regime's orientation before being pooled — which is exactly what the live scorer
    does when it resolves a spec for the current regime.
    """
    parts = []
    for regime, g in test.groupby("regime"):
        r = information_coefficient(g, factor, FWD)
        if r is None:
            continue
        sign = 1
        if table and factor in table:
            sign = table[factor].get(regime, 1)
        parts.append((len(g), r.mean_ic * sign))
    if not parts:
        return None
    w = sum(n for n, _ in parts)
    return sum(n * v for n, v in parts) / w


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

    panel = attach_forward_returns(build_panel(bars), horizons=(21,))
    panel = panel.dropna(subset=["atr_pct"]).reset_index(drop=True)
    bench = store.benchmark("0000-01-01", "9999-12-31", as_of="9999-12-31")
    panel = attach_regimes(panel, classify_regimes(bench))
    panel = panel[panel["regime"].notna()]
    dates = sorted(panel["date"].unique())
    print(f"panel: {len(panel):,} rows, {len(dates):,} dates ({time.time() - t0:.0f}s)")
    print(f"purge {PURGE}d + embargo {EMBARGO}d between train and test\n")

    folds = make_folds(dates, n_folds=4, purge_days=PURGE, embargo_days=EMBARGO,
                       min_train=378)
    if not folds:
        print("not enough history for a purged split")
        return 1

    derived = defaultdict(list)
    results = defaultdict(list)
    for i, (tr_s, tr_e, te_s, te_e) in enumerate(folds, 1):
        cut = dates[max(0, dates.index(tr_e) - PURGE)]
        train = panel[(panel["date"] >= tr_s) & (panel["date"] <= cut)]
        test = panel[(panel["date"] >= te_s) & (panel["date"] <= te_e)]
        table = derive_table(train, FACTORS)
        print(f"fold {i}: train ..{cut}  test {te_s}..{te_e}  "
              f"({train['date'].nunique()} / {test['date'].nunique()} dates)")
        for f in FACTORS:
            fixed = score_with(test, f, None)
            cond = score_with(test, f, table)
            if fixed is None or cond is None:
                continue
            derived[f].append(table.get(f))
            results[f].append((abs(fixed), abs(cond)))
            flips = table.get(f)
            print(f"    {f:<16} fixed |IC| {abs(fixed):.4f}   regime |IC| {abs(cond):.4f}"
                  f"   {'BETTER' if abs(cond) > abs(fixed) else 'worse ':>6}"
                  f"   train table {flips if flips else '(no flip)'}")
        print()

    print("=" * 84)
    print("VERDICT")
    print("=" * 84)
    print(f"  {'factor':<16}{'folds':>7}{'fixed |IC|':>12}{'regime |IC|':>13}"
          f"{'better in':>11}{'stable?':>10}")
    for f in FACTORS:
        rows = results[f]
        if not rows:
            continue
        fixed = float(np.mean([a for a, _ in rows]))
        cond = float(np.mean([b for _, b in rows]))
        wins = sum(1 for a, b in rows if b > a)
        tables = [t for t in derived[f] if t]
        stable = "n/a"
        if tables:
            regimes = set().union(*[set(t) for t in tables])
            agree = all(len({t.get(r) for t in tables if r in t}) == 1 for r in regimes)
            stable = "yes" if agree and len(tables) == len(rows) else "NO"
        print(f"  {f:<16}{len(rows):>7}{fixed:>12.4f}{cond:>13.4f}"
              f"{wins:>6}/{len(rows)}{stable:>10}")

    print("\n  'stable' means every fold's train-derived table agreed on the direction")
    print("  of each flip. A factor that is unstable is noise being re-fitted, not a")
    print("  conditional signal — regardless of whether its out-of-sample IC improved.")
    print("\n  SHIPPED TABLE (fitted on all 5 years) for comparison:")
    for f, t in REGIME_ORIENTATION.items():
        print(f"    {f:<16}{t}")
    print(f"\ndone in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Sweep trade-construction parameters on resolved leads, with a held-out split.

Companion to sweep_stops.py. That answered one parameter (stop width); this answers the
rest of what a lead's trade construction depends on — the R:R floor, the target ceiling,
and how far the measured move projects.

TWO CLASSES OF PARAMETER, reported separately and NOT mixed:

* POST-ENTRY (min_rr, max_reward_atr, measured_move_mult) — applied after a lead
  exists. Sweeping them on backfilled leads is clean: "given these entries, which rule
  would have done better" does not depend on how the entries were chosen.

* ENTRY GATES (adx_min, pullback_max, ...) — decide whether a lead exists at all. The
  backfill replays CURRENT setup logic whose thresholds were calibrated on overlapping
  history, so a lead's presence is partly hindsight. Results here are suggestive only
  and are labelled as such.

Every sweep splits train/test at the midpoint date. The value taken is the one whose
train and test agree, NOT the train optimum — on 2026-09-05 the train optimum for stop
width lost two thirds of its edge out of sample while the stable value held.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/sweep_params.py [bucket]
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import numpy as np                                           # noqa: E402
import pandas as pd                                          # noqa: E402

from barstore.ledger import simulate_trade                   # noqa: E402
from barstore.store.barstore import BarStore                 # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def expectancy(rows) -> tuple:
    """(expectancy_R, n, hit_rate) over a list of r-multiples."""
    rm = np.array([r for r in rows if r is not None])
    if not len(rm):
        return None, 0, 0.0
    wins, losses = rm[rm > 0], rm[rm <= 0]
    hit = len(wins) / len(rm)
    aw = float(wins.mean()) if len(wins) else 0.0
    al = float(-losses.mean()) if len(losses) else 0.0
    return hit * aw - (1 - hit) * al, len(rm), hit


def _simulate(leads, by_ticker, target_fn=None, max_bars=63):
    """R-multiples for a set of leads, optionally re-deriving the target."""
    out = []
    for _, r in leads.iterrows():
        b = by_ticker.get(r["ticker"])
        if b is None or not r.get("atr_pct"):
            continue
        target = target_fn(r) if target_fn else r["target"]
        if target is None or target <= r["entry"]:
            continue
        t = simulate_trade(b, r["as_of"], r["entry"], r["stop"], target,
                           max_bars=max_bars)
        out.append(t.r_multiple)
    return out


def report(name, results, note=""):
    """results: list of (value, train_exp, train_n, test_exp, test_n)."""
    print(f"\n  {name}{('  — ' + note) if note else ''}")
    print(f"    {'value':>8}{'train expR':>13}{'(n)':>7}{'test expR':>12}{'(n)':>7}"
          f"{'gap':>9}")
    stable = None
    for v, tr, trn, te, ten in results:
        if tr is None or te is None:
            continue
        gap = abs(tr - te)
        print(f"    {v:>8.2f}{tr:>13.3f}{trn:>7}{te:>12.3f}{ten:>7}{gap:>9.3f}")
        # "stable and good": test expectancy positive and close to train
        if te > 0 and gap < 0.06 and (stable is None or te > stable[3]):
            stable = (v, tr, trn, te, ten)
    if stable:
        print(f"    -> most stable positive value: {stable[0]:.2f} "
              f"(train {stable[1]:+.3f}, test {stable[3]:+.3f})")
    else:
        print("    -> nothing both positive and stable out of sample")
    return stable


def main() -> int:
    bucket = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    path = os.path.join(data_dir, "backfilled_leads.parquet")
    if not os.path.exists(path):
        print("run scripts/backfill_leads.py first")
        return 1
    store = BarStore(data_dir)
    t0 = time.time()

    L = pd.read_parquet(path)
    L = L[L["bucket"] == bucket]
    if L.empty:
        print(f"no backfilled leads for bucket {bucket}")
        return 1
    dates = sorted(L["as_of"].unique())
    mid = len(dates) // 2
    train_d, test_d = set(dates[:mid]), set(dates[mid:])
    tr, te = L[L["as_of"].isin(train_d)], L[L["as_of"].isin(test_d)]
    print(f"bucket {bucket}: {len(L)} leads over {len(dates)} dates")
    print(f"  train {dates[0]}..{dates[mid-1]}  ({len(tr)} leads)")
    print(f"  test  {dates[mid]}..{dates[-1]}  ({len(te)} leads)")

    bars = store._read_table("bars")
    bars = bars[bars["ticker"].isin(set(L["ticker"]))].sort_values(["ticker", "date"])
    byt = {t: g.reset_index(drop=True) for t, g in bars.groupby("ticker", sort=False)}

    print("\n" + "=" * 74)
    print("POST-ENTRY PARAMETERS — clean evidence")
    print("=" * 74)

    # --- min_rr: publish only leads whose R:R clears a floor -------------
    res = []
    for v in (1.0, 1.25, 1.5, 1.75, 2.0, 2.5):
        a, na, _ = expectancy(_simulate(tr[tr["rr"] >= v], byt))
        b, nb, _ = expectancy(_simulate(te[te["rr"] >= v], byt))
        res.append((v, a, na, b, nb))
    report("min_rr (publish only above this R:R)", res)

    # --- max_reward_atr: cap the target ---------------------------------
    res = []
    for v in (2.0, 3.0, 4.0, 4.5, 6.0, 8.0):
        f = lambda r, v=v: min(r["target"], r["entry"] + v * r["atr_pct"] * r["entry"])
        a, na, _ = expectancy(_simulate(tr, byt, target_fn=f))
        b, nb, _ = expectancy(_simulate(te, byt, target_fn=f))
        res.append((v, a, na, b, nb))
    report("max_reward_atr (target ceiling in ATR)", res)

    # --- measured_move_mult: how far the target projects ----------------
    res = []
    for v in (0.5, 0.75, 1.0, 1.25, 1.5):
        def f(r, v=v):
            base = r["entry"] + (r["target"] - r["entry"]) * v
            return base
        a, na, _ = expectancy(_simulate(tr, byt, target_fn=f))
        b, nb, _ = expectancy(_simulate(te, byt, target_fn=f))
        res.append((v, a, na, b, nb))
    report("target distance multiple (1.0 = current)", res)

    print("\n" + "=" * 74)
    print("ENTRY-GATE PARAMETERS — SUGGESTIVE ONLY")
    print("=" * 74)
    print("  These decide whether a lead EXISTS. The backfill replays current setup")
    print("  logic whose thresholds were calibrated on overlapping history, so a lead's")
    print("  presence here is partly hindsight. Read as direction, not as evidence.")

    if "strength" in L.columns:
        res = []
        for v in (0.0, 0.2, 0.4, 0.6, 0.8):
            a, na, _ = expectancy(_simulate(tr[tr["strength"] >= v], byt))
            b, nb, _ = expectancy(_simulate(te[te["strength"] >= v], byt))
            res.append((v, a, na, b, nb))
        report("min strength (rank filter on matched leads)", res, "suggestive")

    if "atr_pct" in L.columns:
        res = []
        for v in (0.01, 0.02, 0.03, 0.04, 0.05):
            a, na, _ = expectancy(_simulate(tr[tr["atr_pct"] >= v], byt))
            b, nb, _ = expectancy(_simulate(te[te["atr_pct"] >= v], byt))
            res.append((v, a, na, b, nb))
        report("min_atr_pct (volatility floor)", res, "suggestive")

    print(f"\ndone in {time.time() - t0:.0f}s")
    print("\nTake the STABLE value, not the train optimum. On 2026-09-05 the train")
    print("optimum for stop width lost two thirds of its edge out of sample.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

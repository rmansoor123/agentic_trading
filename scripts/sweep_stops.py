"""Sweep stop width on RESOLVED trades — the measurement the live ledger cannot make.

The live ledger showed expectancy rising monotonically with stop width, to +0.426R at
3 ATR. That was selection: at 3 ATR only 11 of 121 trades had closed, and what closes
early is dominated by fast target-hits. This uses backfilled leads with >= 63 bars of
runway, so nearly everything resolves and the closure rate stops being a function of
the parameter.

The closure rate is printed for every row. If it drops materially as the stop widens,
the comparison is still contaminated and the report says so.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/sweep_stops.py [bucket]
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
WIDTHS = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0)


def _stats(results):
    """Expectancy and friends over a list of (r_multiple, bars, reason)."""
    rm = np.array([r for r, _, _ in results])
    wins, losses = rm[rm > 0], rm[rm <= 0]
    hit = len(wins) / len(rm) if len(rm) else 0.0
    aw = float(wins.mean()) if len(wins) else 0.0
    al = float(-losses.mean()) if len(losses) else 0.0
    return {"n": len(rm), "hit": hit, "avg_win": aw, "avg_loss": al,
            "exp": hit * aw - (1 - hit) * al, "total": float(rm.sum()),
            "bars": float(np.median([b for _, b, _ in results]))}


def sweep(leads, by_ticker, widths=WIDTHS, max_bars=63):
    rows = []
    for mult in widths:
        res, unresolved = [], 0
        for _, r in leads.iterrows():
            b = by_ticker.get(r["ticker"])
            if b is None or not r.get("atr_pct"):
                continue
            atr = r["atr_pct"] * r["entry"]
            t = simulate_trade(b, r["as_of"], r["entry"], r["entry"] - mult * atr,
                               r["target"], max_bars=max_bars)
            if t.r_multiple is None:
                unresolved += 1
            else:
                res.append((t.r_multiple, t.bars_held, t.exit_reason))
        if not res:
            continue
        s = _stats(res)
        total = len(res) + unresolved
        s.update({"width": mult, "closure": len(res) / total if total else 0.0,
                  "stopped": sum(1 for _, _, x in res if x == "stop"),
                  "targeted": sum(1 for _, _, x in res if x == "target"),
                  "timed": sum(1 for _, _, x in res if x == "horizon")})
        rows.append(s)
    return pd.DataFrame(rows)


def main() -> int:
    bucket = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    path = os.path.join(data_dir, "backfilled_leads.parquet")
    if not os.path.exists(path):
        print("run scripts/backfill_leads.py first")
        return 1
    store = BarStore(data_dir)
    t0 = time.time()

    leads = pd.read_parquet(path)
    leads = leads[leads["bucket"] == bucket]
    if leads.empty:
        print(f"no backfilled leads for bucket {bucket}")
        return 1
    print(f"bucket {bucket}: {len(leads)} leads over {leads['as_of'].nunique()} dates "
          f"({leads['as_of'].min()} .. {leads['as_of'].max()})\n")

    bars = store._read_table("bars")
    bars = bars[bars["ticker"].isin(set(leads["ticker"]))].sort_values(["ticker", "date"])
    by_ticker = {t: g.reset_index(drop=True) for t, g in bars.groupby("ticker", sort=False)}

    df = sweep(leads, by_ticker)
    print("STOP WIDTH SWEEP — every trade has >= 63 bars of runway")
    print(f"  {'ATR':>5}{'closed':>8}{'closure':>9}{'hit%':>7}{'avgW':>7}{'avgL':>7}"
          f"{'expR':>9}{'totR':>9}{'stop':>6}{'targ':>6}{'time':>6}{'bars':>6}")
    for _, r in df.iterrows():
        print(f"  {r['width']:>5.2f}{int(r['n']):>8}{r['closure']*100:>8.0f}%"
              f"{r['hit']*100:>6.0f}%{r['avg_win']:>7.2f}{r['avg_loss']:>7.2f}"
              f"{r['exp']:>+9.3f}{r['total']:>+9.1f}"
              f"{int(r['stopped']):>6}{int(r['targeted']):>6}{int(r['timed']):>6}"
              f"{r['bars']:>6.0f}")

    lo, hi = df["closure"].min(), df["closure"].max()
    print(f"\n  closure rate ranges {lo*100:.0f}%–{hi*100:.0f}% across widths.")
    if hi - lo > 0.15:
        print("  WARNING: closure varies by more than 15 points, so wider stops are")
        print("  still resolving a different (and more favourable) subset. Treat the")
        print("  comparison as contaminated.")
    else:
        print("  Closure is stable across widths, so the comparison is like-for-like.")

    best = df.loc[df["exp"].idxmax()]
    cur = df[df["width"] == 1.0]
    print(f"\n  current width 1.00 ATR: expectancy "
          f"{float(cur['exp'].iloc[0]):+.3f}R" if len(cur) else "")
    print(f"  best width {best['width']:.2f} ATR: expectancy {best['exp']:+.3f}R")
    if len(cur) and best["exp"] > float(cur["exp"].iloc[0]):
        print(f"  -> widening to {best['width']:.2f} would have improved expectancy by "
              f"{best['exp'] - float(cur['exp'].iloc[0]):+.3f}R per trade")
    print("\n  Still IN-SAMPLE on one replay. Confirm on a held-out date range before")
    print("  changing config — see the walk-forward discipline in DECISIONS.md.")
    print(f"\ndone in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())

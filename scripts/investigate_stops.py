"""Why do bucket-2 trades stop out on day one?

The ledger reported 25 stops of 35 closed trades with a MEDIAN HOLD OF 1 BAR, while
bucket 2's 3-day forward return is the best of any bucket (+0.85%). That combination
says the direction is right and the trade structure is wrong — the stop sits inside
normal daily noise.

This measures, rather than reasons about, three things:
  1. how wide the stop actually is relative to a day's range
  2. what a wider stop would have produced, sweeping the width
  3. whether the entry itself is the problem (adverse excursion before the move)

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/investigate_stops.py [bucket]
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import numpy as np                                           # noqa: E402
import pandas as pd                                          # noqa: E402

from barstore.ledger import normalize_journal, simulate_trade  # noqa: E402
from barstore.store.barstore import BarStore                 # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    bucket = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    store = BarStore(data_dir)

    journal = pd.read_parquet(os.path.join(data_dir, "lead_journal.parquet"))
    j = normalize_journal(journal)
    j = j[j["source"] == "legacy"]   # legacy long leads only: re-simulates every row as a long
    j = j[j["bucket"] == bucket].copy()
    if j.empty:
        print(f"no journaled leads for bucket {bucket}")
        return 1
    print(f"bucket {bucket}: {len(j)} journaled leads over "
          f"{j['as_of'].nunique()} dates\n")

    bars = store._read_table("bars")
    bars = bars[bars["ticker"].isin(set(j["ticker"]))].sort_values(["ticker", "date"])
    by_ticker = {t: g.reset_index(drop=True) for t, g in bars.groupby("ticker", sort=False)}

    # ---- 1. how wide is the stop, really? ------------------------------
    print("=" * 76)
    print("1. STOP WIDTH vs the name's own daily range")
    print("=" * 76)
    rows = []
    for _, r in j.iterrows():
        b = by_ticker.get(r["ticker"])
        if b is None:
            continue
        stop_pct = abs(r["entry"] - r["stop"]) / r["entry"]
        rows.append({"stop_pct": stop_pct, "atr_pct": r["atr_pct"],
                     "stop_in_atr": stop_pct / r["atr_pct"] if r["atr_pct"] else np.nan})
    d = pd.DataFrame(rows)
    print(f"  stop distance   median {d['stop_pct'].median()*100:5.2f}% of price")
    print(f"  name's ATR      median {d['atr_pct'].median()*100:5.2f}% of price")
    print(f"  stop in ATRs    median {d['stop_in_atr'].median():5.2f}  "
          f"(25th {d['stop_in_atr'].quantile(.25):.2f}, 75th {d['stop_in_atr'].quantile(.75):.2f})")
    tight = (d["stop_in_atr"] < 1.0).mean()
    print(f"\n  {tight*100:.0f}% of stops sit INSIDE one ATR — i.e. inside a single")
    print("  average day's range, so ordinary noise reaches them.")

    # ---- 2. sweep the stop width ---------------------------------------
    print("\n" + "=" * 76)
    print("2. WHAT A WIDER STOP WOULD HAVE PRODUCED")
    print("=" * 76)
    print("  Re-simulating every journaled lead with the stop moved, target unchanged.")
    print(f"  {'stop (ATR)':>11}{'closed':>8}{'hit%':>7}{'avgW':>7}{'avgL':>7}"
          f"{'expR':>9}{'totR':>8}{'med bars':>10}")
    best = None
    for mult in (0.5, 0.75, 1.0, 1.5, 2.0, 2.5, 3.0):
        res = []
        for _, r in j.iterrows():
            b = by_ticker.get(r["ticker"])
            if b is None or not r["atr_pct"]:
                continue
            atr = r["atr_pct"] * r["entry"]
            stop = r["entry"] - mult * atr
            t = simulate_trade(b, r["as_of"], r["entry"], stop, r["target"],
                               max_bars=21)
            if t.r_multiple is not None:
                res.append((t.r_multiple, t.bars_held, t.exit_reason))
        if not res:
            continue
        rm = np.array([x[0] for x in res])
        wins, losses = rm[rm > 0], rm[rm <= 0]
        hit = len(wins) / len(rm)
        aw = wins.mean() if len(wins) else 0.0
        al = -losses.mean() if len(losses) else 0.0
        exp = hit * aw - (1 - hit) * al
        bars = np.median([x[1] for x in res])
        print(f"  {mult:>11.2f}{len(rm):>8}{hit*100:>6.0f}%{aw:>7.2f}{al:>7.2f}"
              f"{exp:>+9.3f}{rm.sum():>+8.1f}{bars:>10.0f}")
        if best is None or exp > best[1]:
            best = (mult, exp)
    if best:
        print(f"\n  apparent best at {best[0]:.2f} ATR ({best[1]:+.3f}R) — BUT SEE BELOW")
    print("\n  WHY THIS SWEEP CANNOT BE READ AS AN ANSWER:")
    print("  A wider stop does not only avoid losses, it stops trades RESOLVING at all.")
    print("  The `closed` column collapses as the stop widens, and what still closes is")
    print("  dominated by trades that hit their TARGET quickly. So expectancy rises by")
    print("  selection, not by skill — the unresolved losers are simply not counted yet.")
    print("  Judge a stop width only on a sample where nearly everything has closed.")

    # ---- 3. is the entry itself early? ---------------------------------
    print("\n" + "=" * 76)
    print("3. MAXIMUM ADVERSE EXCURSION — how far do winners go against you first?")
    print("=" * 76)
    mae_win, mae_loss = [], []
    for _, r in j.iterrows():
        b = by_ticker.get(r["ticker"])
        if b is None or not r["atr_pct"]:
            continue
        fut = b[b["date"] > r["as_of"]].head(5)
        if len(fut) < 5:
            continue
        entry = float(fut.iloc[0]["open"])
        atr = r["atr_pct"] * entry
        low = float(fut["low"].min())
        high = float(fut["high"].max())
        mae = (entry - low) / atr if atr else np.nan
        won = high >= r["target"]
        (mae_win if won else mae_loss).append(mae)
    if mae_win:
        print(f"  eventual winners  ({len(mae_win):>3}): median MAE "
              f"{np.median(mae_win):.2f} ATR, 75th {np.percentile(mae_win,75):.2f}")
    if mae_loss:
        print(f"  eventual losers   ({len(mae_loss):>3}): median MAE "
              f"{np.median(mae_loss):.2f} ATR, 75th {np.percentile(mae_loss,75):.2f}")
    if mae_win:
        print(f"\n  A stop tighter than {np.percentile(mae_win,75):.2f} ATR would have")
        print("  removed a quarter of the eventual WINNERS before they worked.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

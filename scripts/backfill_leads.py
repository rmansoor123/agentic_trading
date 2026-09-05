"""Generate leads as of past dates, so exit rules can be swept on RESOLVED trades.

The live ledger cannot yet answer the stop-width question: at a 3-ATR stop only 11 of
121 trades had closed, so expectancy rose by selection rather than skill. This produces
leads from dates far enough back that essentially every trade has finished.

WHAT THIS IS AND IS NOT. It is a point-in-time replay of the CURRENT setup logic — the
same detectors, the same config, run on data truncated to each past date. It is not a
backtest of the system as it existed then, and it cannot validate the setups themselves:
those thresholds were calibrated on overlapping history, so a lead's existence here is
partly a product of hindsight.

It IS valid for the question asked. Stop width is applied AFTER a lead exists, so
sweeping it on a fixed set of leads asks "given these entries, which exit rule would
have done better?" — and that answer does not depend on how the entries were chosen.

Every metric is computed from bars <= as_of only. Fundamentals are excluded entirely:
they are a current snapshot with no history, so any bucket 5-7 lead would carry today's
P/E applied to a past date. Only the setup buckets (2-4) are generated.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/backfill_leads.py [n_dates] [spacing]
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pandas as pd                                          # noqa: E402

from barstore import horizons as H                           # noqa: E402
from barstore import metrics as M                            # noqa: E402
from barstore.config import load_config                      # noqa: E402
from barstore.leads import RiskBudget, generate              # noqa: E402
from barstore.indicators.relative import window_return       # noqa: E402
from barstore.setups.micro_swing import PullbackInUptrend    # noqa: E402
from barstore.setups.overnight import OversoldBounce, StrongCloseContinuation  # noqa: E402
from barstore.setups.swing import MomentumContinuation, BaseBreakout  # noqa: E402
from barstore.store.barstore import BarStore                 # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_CONFIG = os.path.join(ROOT, "config.yaml")
_RS_WINDOW = 63
_HISTORY = 400

SETUPS = {2: [OversoldBounce(), StrongCloseContinuation()],
          3: [PullbackInUptrend()],
          4: [MomentumContinuation(), BaseBreakout()]}

# Fundamentals are a CURRENT snapshot with no history — including them would apply
# today's P/E to a past date. Setup buckets do not use them; composite buckets do, and
# are therefore not generated here.
_PRICE_ONLY = tuple(m for m in H.required_metrics([H.get(b) for b in SETUPS])
                    if m not in ("pe", "pb", "ps", "peg", "ev_ebitda", "roe",
                                 "profit_margin", "dividend_yield", "eps_growth",
                                 "analyst", "market_cap"))


def leads_as_of(store, bars: pd.DataFrame, secs: pd.DataFrame, as_of: str,
                params: dict, top_n: int) -> pd.DataFrame:
    """Run the setup detectors on data truncated to `as_of`."""
    hist = bars[bars["date"] <= as_of]
    if hist.empty:
        return pd.DataFrame()
    last = hist.sort_values("date").groupby("ticker").tail(20)
    liq = (last.assign(dv=last["close"] * last["volume"])
               .groupby("ticker")
               .agg(price=("close", "last"), dollar_volume=("dv", "mean"))
               .reset_index())
    u = secs.merge(liq, on="ticker", how="inner")
    # Universe gate WITHOUT market cap: cap is a current snapshot, and applying it to a
    # past date is the same lookahead as the fundamentals. Liquidity and price come from
    # the bars themselves and are point-in-time.
    u = u[(u["type"].astype(str).str.lower() == "common")
          & (u["dollar_volume"].fillna(0) >= 5e6)
          & (u["price"].fillna(0) >= 5)]
    tickers = set(u["ticker"])
    if not tickers:
        return pd.DataFrame()

    hist = (hist[hist["ticker"].isin(tickers)]
            .sort_values(["ticker", "date"])
            .groupby("ticker", sort=False).tail(_HISTORY))
    by_ticker = {t: g.reset_index(drop=True) for t, g in hist.groupby("ticker", sort=False)}

    bench = store.benchmark("0000-01-01", as_of, as_of=as_of)
    bench_ret = (window_return(pd.Series(bench["close"], dtype="float64"), _RS_WINDOW)
                 if not bench.empty else None)
    sector_of = dict(zip(u["ticker"], u["sector"]))
    peer: dict[str, list] = {}
    for t, g in by_ticker.items():
        r = window_return(pd.Series(g["close"], dtype="float64"), _RS_WINDOW)
        if r is not None:
            peer.setdefault(sector_of.get(t) or "", []).append(r)
    sector_ret = {k: sum(v) / len(v) for k, v in peer.items() if v}

    sec_rows = secs.set_index("ticker").to_dict("index")
    rows = []
    for t, g in by_ticker.items():
        if len(g) < 210:
            continue
        row = sec_rows.get(t, {})
        mi = M.MetricInput(ticker=t, bars=g,
                           security={"sector": row.get("sector")},
                           bench_return=bench_ret,
                           sector_return=sector_ret.get(sector_of.get(t) or ""))
        rows.append({"ticker": t, **M.compute(mi, _PRICE_ONLY)})
    metrics = pd.DataFrame(rows)
    if metrics.empty:
        return pd.DataFrame()
    metrics["as_of"] = as_of
    return generate(metrics, by_ticker, SETUPS, params,
                    RiskBudget(), as_of=as_of, top_n=top_n)


def main() -> int:
    n_dates = int(sys.argv[1]) if len(sys.argv) > 1 else 24
    spacing = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    store = BarStore(data_dir)
    t0 = time.time()

    cfg = load_config(_CONFIG).leads
    params = {int(k): v for k, v in (cfg.get("buckets", {}) or {}).items()}
    top_n = int(cfg.get("top_n", 25))

    secs = store._read_table("securities")[["ticker", "type", "sector"]]
    bars = store._read_table("bars")
    dates = sorted(bars["date"].unique())

    # Leave 63 trading days of runway so even the longest simulated hold resolves.
    end_i = len(dates) - 64
    picks = [dates[end_i - i * spacing] for i in range(n_dates)][::-1]
    print(f"generating leads for {len(picks)} dates, {spacing} trading days apart")
    print(f"range {picks[0]} .. {picks[-1]} (all have >= 63 bars of runway)\n")

    all_leads = []
    for i, d in enumerate(picks, 1):
        got = leads_as_of(store, bars, secs, d, params, top_n)
        if not got.empty:
            all_leads.append(got)
        print(f"  {i:>2}/{len(picks)}  {d}  {len(got):>3} leads  "
              f"({time.time() - t0:.0f}s)")

    out = (pd.concat(all_leads, ignore_index=True) if all_leads
           else pd.DataFrame())
    path = os.path.join(data_dir, "backfilled_leads.parquet")
    out.to_parquet(path, index=False)
    print(f"\nwrote {len(out)} leads -> {path}")
    if not out.empty:
        for b, g in out.groupby("bucket"):
            print(f"  bucket {b}: {len(g):>4} leads, median R:R {g['rr'].median():.2f}")
    print(f"done in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())

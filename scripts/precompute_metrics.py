"""Precompute every horizon-declared metric for the gated universe.

Writes data/metrics.parquet — one row per ticker, one column per metric. This is the
input to setup detection (buckets 2-4) and composite scoring (buckets 5-7), and the
reference frame (ATR, ADR, prior-day levels, gap stats) the intraday layer normalises
live ticks against.

The work list comes from barstore.horizons — adding a metric to a Horizon is enough to
get it computed here; there is no second list to maintain.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_metrics.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pandas as pd                                          # noqa: E402

from barstore import horizons as H                           # noqa: E402
from barstore import metrics as M                            # noqa: E402
from barstore.store.barstore import BarStore                 # noqa: E402
from barstore.indicators.relative import window_return       # noqa: E402
from barstore import sessions as S                           # noqa: E402
from barstore import splits                                  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_RS_WINDOW = 63
_HISTORY_BARS = 400          # enough for a 252-day lookback plus slack

# Universe gate — common stock only, liquid enough to trade. Matches the gate used by
# the intraday watchlist so both halves of the platform see the same universe.
_MIN_MARKET_CAP = 300e6
_MIN_DOLLAR_VOLUME = 5e6
_MIN_PRICE = 5.0
# A name must have traded RECENTLY. The liquidity gate below takes each ticker's last
# 20 bars regardless of when they occurred, so a SPAC delisted in 2020 still shows 20
# bars of healthy volume and passes. Five such names sat in the universe and two
# produced leads on 2026-09-04: CMII, dead since 2022-02-18, carried a 3-month return
# of +27,542% from an unadjusted reverse split. delistings.parquet does not catch them.
_MAX_STALE_DAYS = 10


def _gated_universe(store, secs: pd.DataFrame, bars: pd.DataFrame,
                    as_of: str | None = None) -> pd.DataFrame:
    if as_of:
        fresh = bars.groupby("ticker")["date"].max()
        cutoff = (pd.Timestamp(as_of) - pd.Timedelta(days=_MAX_STALE_DAYS)).strftime("%Y-%m-%d")
        alive = set(fresh[fresh >= cutoff].index)
        dropped = bars["ticker"].nunique() - len(alive)
        bars = bars[bars["ticker"].isin(alive)]
        if dropped:
            print(f"excluded {dropped} tickers with no bar since {cutoff} (delisted or halted)")
    last = bars.sort_values("date").groupby("ticker").tail(20)
    liq = (last.assign(dv=last["close"] * last["volume"])
               .groupby("ticker")
               .agg(price=("close", "last"), dollar_volume=("dv", "mean"))
               .reset_index())
    u = secs.merge(liq, on="ticker", how="inner")
    return u[(u["type"].astype(str).str.lower() == "common")
             & (u["market_cap"].fillna(0) >= _MIN_MARKET_CAP)
             & (u["dollar_volume"].fillna(0) >= _MIN_DOLLAR_VOLUME)
             & (u["price"].fillna(0) >= _MIN_PRICE)]


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    store = BarStore(data_dir)
    t0 = time.time()

    names = H.required_metrics(H.batch_horizons())
    missing = M.unregistered(names)
    if missing:
        print(f"ERROR: horizons declare metrics with no computation: {missing}")
        return 1
    print(f"computing {len(names)} metrics for the batch horizons...")

    secs = store._read_table("securities")
    bars = store._read_table("bars")

    # Trim to real trading sessions BEFORE any metric reads a bar. The vendor prints a
    # few dozen rows on market holidays — 47 on 2026-09-07, including sub-penny prints
    # and a $8,252 close on a $5 stock. Left in, they corrupt the latest bar for those
    # names AND move bars["date"].max() onto a day the market was shut, which is where
    # every downstream `as_of` comes from.
    raw_max = str(bars["date"].max())
    bars = S.drop_non_sessions(bars)
    as_of = S.last_session(bars)
    if as_of is None:
        print("ERROR: no date in the store has session-level breadth")
        return 1
    if as_of != raw_max:
        print(f"NOTE: {raw_max} is not a trading session (holiday or partial feed) "
              f"— as_of is {as_of}")
    universe = _gated_universe(store, secs, bars, as_of=as_of)
    tickers = list(universe["ticker"])
    print(f"gated universe: {len(tickers)} of {secs['ticker'].nunique()} securities")

    # Benchmark return once — an empty benchmark nulls rs_spy for the whole run, so
    # say so loudly rather than writing a table with a silently dead column.
    bench = store.benchmark("0000-01-01", "9999-12-31", as_of="9999-12-31")
    bench_closes = (pd.Series(bench["close"], dtype="float64").tail(_HISTORY_BARS)
                    if not bench.empty else None)
    bench_return = (window_return(pd.Series(bench["close"], dtype="float64"), _RS_WINDOW)
                    if not bench.empty else None)
    if bench_return is None:
        print("WARNING: no benchmark return — rs_spy will be null for every ticker")

    hist = (bars[bars["ticker"].isin(set(tickers))]
            .sort_values(["ticker", "date"])
            .groupby("ticker", sort=False)
            .tail(_HISTORY_BARS))
    # today's shares throughout: without this a split reads as a crash (SNDK -96% in six months, 2026-12)
    acts = store._read_table("corporate_actions")
    acts = acts[(acts["type"] == "split") & (acts["ex_date"].astype(str) <= as_of)]
    by_split = dict(tuple(acts.groupby("ticker")))
    none, by_ticker, unseen = acts.iloc[:0], {}, []
    for t, g in hist.groupby("ticker", sort=False):
        by_ticker[t], odd = splits.adjust(g, by_split.get(t, none))
        unseen += [f"{t} {d}" for d in odd]
    if unseen:
        print(f"splits on record that the prices do not show, not applied: {', '.join(unseen)}")

    # Peer returns at two granularities. Industry (162 groups) is far finer than sector
    # (11) and separates a semiconductor from a software name that share "Technology".
    sector_of = dict(zip(universe["ticker"], universe["sector"]))
    industry_of = dict(zip(universe["ticker"], universe.get("industry", universe["sector"])))
    peer: dict[str, list[float]] = {}
    ipeer: dict[str, list[float]] = {}
    for t, g in by_ticker.items():
        r = window_return(pd.Series(g["close"], dtype="float64"), _RS_WINDOW)
        if r is not None:
            peer.setdefault(sector_of.get(t) or "", []).append(r)
            ipeer.setdefault(industry_of.get(t) or "", []).append(r)
    sector_return = {k: sum(v) / len(v) for k, v in peer.items() if v}
    # An industry with too few members is not a peer group, it is the name itself.
    industry_return = {k: sum(v) / len(v) for k, v in ipeer.items() if len(v) >= 5}

    sec_rows = secs.set_index("ticker").to_dict("index")
    rows = []
    for i, t in enumerate(tickers, 1):
        g = by_ticker.get(t)
        if g is None or len(g) < 30:
            continue
        mi = M.MetricInput(ticker=t, bars=g, security=sec_rows.get(t, {}),
                           bench_return=bench_return,
                           sector_return=sector_return.get(sector_of.get(t) or ""),
                           industry_return=industry_return.get(industry_of.get(t) or ""),
                           bench_closes=bench_closes)
        rows.append({"ticker": t, **M.compute(mi, names)})
        if i % 400 == 0:
            print(f"  {i}/{len(tickers)}...")

    df = pd.DataFrame(rows)
    df["as_of"] = as_of
    out = os.path.join(data_dir, "metrics.parquet")
    df.to_parquet(out, index=False)

    filled = {c: df[c].notna().mean() for c in df.columns if c not in ("ticker", "as_of")}
    weak = sorted((c for c, f in filled.items() if f < 0.5), key=lambda c: filled[c])
    print(f"wrote {len(df)} rows x {len(names)} metrics -> {out} ({time.time() - t0:.0f}s)")
    if weak:
        print("metrics under 50% populated: "
              + ", ".join(f"{c} {filled[c]*100:.0f}%" for c in weak))
    return 0


if __name__ == "__main__":
    sys.exit(main())

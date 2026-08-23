"""Synthetic demo dataset generator.

Produces a *real, validated* BarStore via the exact same write path a live ingest
uses, so the unchanged engine runs on it. The data is fabricated (seeded geometric
Brownian motion) — recognizable tickers are used only for readability; the store is
flagged survivorship-biased and the vendor is "synthetic-demo" so it is never mistaken
for real market data.

Swap to real data later by pointing the app at a store built from a real ingest —
nothing else changes.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.store.barstore import BarStore
from barstore.validate.validator import QualityValidator

BENCHMARK = "SPY"

# (ticker, name, sector, annual_drift, annual_vol, start_price)
_PROFILES = [
    ("AAPL",  "Apple Inc.",            "Technology",      0.18, 0.26, 180.0),
    ("MSFT",  "Microsoft Corp.",       "Technology",      0.16, 0.24, 330.0),
    ("NVDA",  "NVIDIA Corp.",          "Technology",      0.35, 0.45, 120.0),
    ("AMZN",  "Amazon.com Inc.",       "Consumer Disc.",  0.12, 0.30, 140.0),
    ("GOOGL", "Alphabet Inc.",         "Communication",   0.10, 0.25, 150.0),
    ("XOM",   "Exxon Mobil Corp.",     "Energy",          0.05, 0.22, 110.0),
    ("JPM",   "JPMorgan Chase & Co.",  "Financials",      0.08, 0.20, 190.0),
    ("JNJ",   "Johnson & Johnson",     "Health Care",     0.03, 0.15, 155.0),
    ("WMT",   "Walmart Inc.",          "Consumer Staples",0.09, 0.16, 65.0),
    ("TSLA",  "Tesla Inc.",            "Consumer Disc.", -0.05, 0.55, 240.0),
]
DEMO_TICKERS = [p[0] for p in _PROFILES]

_TRADING_DAYS_PER_YEAR = 252


def _gbm_ohlcv(rng: np.random.Generator, n: int, drift: float, vol: float,
               start_price: float) -> pd.DataFrame:
    """Generate a clean OHLCV path whose bars always pass the quality gate
    (positive prices, high>=low, high/low bracket open/close)."""
    mu = drift / _TRADING_DAYS_PER_YEAR
    sigma = vol / np.sqrt(_TRADING_DAYS_PER_YEAR)

    z = rng.standard_normal(n)
    log_rets = (mu - 0.5 * sigma ** 2) + sigma * z
    close = start_price * np.exp(np.cumsum(log_rets))

    prev_close = np.empty(n)
    prev_close[0] = start_price
    prev_close[1:] = close[:-1]
    open_ = prev_close * np.exp(0.3 * sigma * rng.standard_normal(n))

    hi_pad = np.abs(0.5 * sigma * rng.standard_normal(n))
    lo_pad = np.abs(0.5 * sigma * rng.standard_normal(n))
    high = np.maximum(open_, close) * (1.0 + hi_pad)
    low = np.minimum(open_, close) * (1.0 - lo_pad)
    volume = rng.integers(500_000, 20_000_000, size=n)

    return pd.DataFrame({
        "open": np.round(open_, 4), "high": np.round(high, 4),
        "low": np.round(low, 4), "close": np.round(close, 4),
        "volume": volume,
    })


def generate_demo_store(data_dir: str, *, seed: int = 7, years: int = 2,
                        end: str = "2026-06-26") -> BarStore:
    rng = np.random.default_rng(seed)

    end_ts = pd.Timestamp(end)
    start_ts = end_ts - pd.DateOffset(years=years)
    dates = pd.bdate_range(start_ts, end_ts)
    date_strs = [d.strftime("%Y-%m-%d") for d in dates]
    n = len(dates)
    mid = n // 2

    # one 2:1 split (NVDA) and quarterly dividends (JNJ) so the adjustment engine runs
    split_ticker, split_date = "NVDA", date_strs[mid]
    div_ticker = "JNJ"

    all_bars = []
    securities = []
    actions = []

    for ticker, name, sector, drift, vol, start_price in _PROFILES:
        ohlcv = _gbm_ohlcv(rng, n, drift, vol, start_price)
        ohlcv.insert(0, "date", date_strs)
        ohlcv.insert(0, "ticker", ticker)

        if ticker == split_ticker:
            # 2:1 split: raw prices halve on/after the ex-date (adjustment makes it
            # continuous point-in-time). The -50% close move is exempt as a corp action.
            mask = ohlcv["date"] >= split_date
            for col in ("open", "high", "low", "close"):
                ohlcv.loc[mask, col] = (ohlcv.loc[mask, col] * 0.5).round(4)
            actions.append({"ticker": ticker, "ex_date": split_date, "type": "split", "value": 2.0})

        if ticker == div_ticker:
            for q in range(1, n, _TRADING_DAYS_PER_YEAR // 4):
                actions.append({"ticker": ticker, "ex_date": date_strs[q],
                                "type": "dividend", "value": 0.95})

        ohlcv["source"] = "synthetic-demo"
        ohlcv["ingested_at"] = "2026-06-28T00:00:00"
        all_bars.append(ohlcv)
        eps = round(float(rng.uniform(1.0, 12.0)), 2)
        securities.append({
            "ticker": ticker, "name": name, "exchange": "NASDAQ", "type": "common",
            "sector": sector, "industry": sector, "first_date": date_strs[0],
            "last_date": date_strs[-1], "is_active": True,
            "market_cap": round(start_price * 1e9, 2),
            "shares_outstanding": round(1e9, 2),
            # fabricated valuation/quality fields so the demo Analyze page shows
            # a realistic spread of fundamental flags across tickers.
            "pe": round(float(rng.uniform(8.0, 40.0)), 2),
            "peg": round(float(rng.uniform(0.5, 3.0)), 2),
            "pb": round(float(rng.uniform(0.5, 8.0)), 2),
            "ps": round(float(rng.uniform(1.0, 15.0)), 2),
            "ev_ebitda": round(float(rng.uniform(6.0, 25.0)), 2),
            "profit_margin": round(float(rng.uniform(-0.05, 0.30)), 4),
            "roe": round(float(rng.uniform(-0.05, 0.35)), 4),
            "dividend_yield": round(float(rng.uniform(0.0, 0.05)), 4),
            "eps": eps,
            "eps_est_next_year": round(eps * float(rng.uniform(0.9, 1.3)), 2),
            "analyst_target": round(start_price * float(rng.uniform(0.85, 1.3)), 2),
        })

    bars = pd.concat(all_bars, ignore_index=True)
    bench = _gbm_ohlcv(rng, n, drift=0.09, vol=0.16, start_price=450.0)
    bench.insert(0, "date", date_strs)

    store = BarStore(data_dir)
    store.write_bars(bars)
    store.write_corporate_actions(
        pd.DataFrame(actions, columns=["ticker", "ex_date", "type", "value"]))
    store.write_securities(pd.DataFrame(securities))
    store.write_benchmark(bench)
    store.write_delistings(
        pd.DataFrame(columns=["ticker", "delist_date", "reason", "final_value"]))
    store.set_meta(universe_asof=date_strs[-1],
                   history_range=f"{date_strs[0]}..{date_strs[-1]}",
                   vendor="synthetic-demo", benchmark_symbol=BENCHMARK)

    # honour the real quality gate before marking the store usable
    report = QualityValidator(max_daily_return=0.5).validate(
        store._read_table("bars"), store._read_table("corporate_actions"))
    if report.quarantined:
        raise RuntimeError(f"synthetic data failed quality gate: {report.quarantined}")
    store.mark_validated("2026-06-28T00:00:01")
    return store

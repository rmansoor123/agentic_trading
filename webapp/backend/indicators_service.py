"""IndicatorsService — per-stock indicator analysis, precompute, and screening.

Builds an `IndicatorContext` from the BarStore (bounded adjusted history, the
securities row's fundamentals, SPY 63d return, sector-peer average 63d return),
runs the pure `flags.analyze` catalog, and caches a long-form indicator table
(`data/indicators.parquet`) that the API screens against instantly.
"""
from __future__ import annotations

import os

import pandas as pd

from barstore.config import load_config
from barstore.store.barstore import BarStore
from barstore.indicators import flags
from barstore.indicators.relative import window_return
from barstore import sessions
from service import BadRequest

_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "config.yaml")
_RS_WINDOW = 63
_HISTORY_BARS = 300          # bounded window fed to the indicator math

_DESCRIPTIONS = {
    "ma_cross": "50/200-day moving-average cross (golden/death cross).",
    "macd": "MACD histogram (fast/slow EMA momentum).",
    "rsi": "14-day Relative Strength Index (overbought/oversold).",
    "adx": "14-day ADX trend strength + direction vs the 50-day MA.",
    "momentum": "63-day rate of change.",
    "bollinger_pctb": "Bollinger %B (position within 20/2σ bands).",
    "stochastic": "14/3 Stochastic %K (overbought/oversold).",
    "pct_52w": "Position within the trailing 52-week range.",
    "obv_slope": "On-Balance-Volume slope (accumulation/distribution).",
    "atr_pct": "14-day ATR as % of price — volatility regime (context only).",
    "pe": "Price / earnings.",
    "peg": "P/E to earnings-growth.",
    "pb": "Price / book.",
    "ps": "Price / sales.",
    "ev_ebitda": "Enterprise value / EBITDA.",
    "profit_margin": "Net profit margin.",
    "roe": "Return on equity.",
    "dividend_yield": "Trailing dividend yield.",
    "eps_growth": "Estimated next-year EPS growth.",
    "rs_spy": "Relative strength vs the S&P 500 over 63 days.",
    "rs_sector": "Relative strength vs sector peers over 63 days.",
    "analyst": "Upside to the mean Wall Street price target.",
}


class IndicatorsService:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        self.store = BarStore(data_dir)
        self.table_path = os.path.join(data_dir, "indicators.parquet")
        try:
            self.thresholds = load_config(_CONFIG_PATH).indicators or {}
        except Exception:                            # noqa: BLE001 — code defaults
            self.thresholds = {}
        self._ret_cache: dict[str, float | None] = {}
        self._session_dates: list[str] | None = None

    # ---- window / context helpers ---------------------------------------
    def _dates(self) -> list[str]:
        """Trading sessions only, most recent last.

        NOT every date in bars. The vendor prints a handful of rows on market holidays
        — 47 on Labor Day 2026-09-07 — and this helper is where every legacy as_of on
        the web side comes from, so those rows put a closed market on the Today page
        while the data underneath was Friday's. Cached: the coverage scan groups the
        whole bar table and this is called repeatedly per request.
        """
        if self._session_dates is None:
            bars = self.store._read_table("bars")
            cov = sessions.session_coverage(bars)
            self._session_dates = sorted(cov[cov >= sessions.MIN_COVERAGE].index.tolist())
        return self._session_dates

    def _as_of(self) -> str:
        dates = self._dates()
        if not dates:
            raise BadRequest("store has no bars")
        return dates[-1]

    def _start(self, dates: list[str]) -> str:
        return dates[max(0, len(dates) - _HISTORY_BARS - 20)]

    def _ticker_return(self, ticker: str, start: str, as_of: str) -> float | None:
        key = ticker
        if key in self._ret_cache:
            return self._ret_cache[key]
        hist = self.store.history(ticker, start, as_of, as_of)
        val = None if hist.empty else window_return(
            pd.Series(hist["close"], dtype="float64"), _RS_WINDOW)
        self._ret_cache[key] = val
        return val

    def _bench_return(self, start: str, as_of: str) -> float | None:
        bench = self.store.benchmark(start, as_of, as_of=as_of)
        if bench.empty:
            return None
        return window_return(pd.Series(bench["close"], dtype="float64"), _RS_WINDOW)

    def _sector_returns(self, secs: pd.DataFrame, tickers: list[str],
                        start: str, as_of: str) -> dict[str, float]:
        """Average 63d return per sector over the given tickers (skips None)."""
        by_sector: dict[str, list[float]] = {}
        sector_of = dict(zip(secs["ticker"], secs.get("sector", "")))
        for t in tickers:
            r = self._ticker_return(t, start, as_of)
            if r is None:
                continue
            sec = sector_of.get(t) or ""
            by_sector.setdefault(sec, []).append(r)
        return {s: sum(v) / len(v) for s, v in by_sector.items() if v}

    def _context(self, ticker: str, secs_row: dict, start: str, as_of: str,
                 bench_return: float | None,
                 sector_return: float | None) -> flags.IndicatorContext:
        hist = self.store.history(ticker, start, as_of, as_of)
        cols = ["open", "high", "low", "close", "volume"]
        frame = hist[cols].reset_index(drop=True) if not hist.empty else \
            pd.DataFrame(columns=cols)
        return flags.IndicatorContext(frame, secs_row, bench_return, sector_return)

    # ---- public API ------------------------------------------------------
    def analyze(self, ticker: str) -> dict:
        ticker = ticker.upper()
        row = self.store.metadata(ticker)
        if not row:
            raise BadRequest(f"unknown ticker '{ticker}'")
        dates = self._dates()
        as_of = dates[-1]
        start = self._start(dates)
        secs = self.store._read_table("securities")
        sector = row.get("sector") or ""
        peers = secs[secs["sector"] == sector]["ticker"].tolist() if sector else [ticker]
        bench_return = self._bench_return(start, as_of)
        sector_return = self._sector_returns(secs, peers, start, as_of).get(sector)
        ctx = self._context(ticker, row, start, as_of, bench_return, sector_return)
        out = flags.analyze(ctx, self.thresholds)
        return {"ticker": ticker, "as_of": as_of, **out}

    def precompute(self) -> int:
        dates = self._dates()
        if not dates:
            return 0
        as_of = dates[-1]
        start = self._start(dates)
        secs = self.store._read_table("securities")
        tickers = self.store.universe(as_of, min_price=self.MIN_PRICE,
                                      min_dollar_volume=self.MIN_DOLLAR_VOLUME)
        if not tickers:
            tickers = secs["ticker"].tolist()
        self._ret_cache.clear()
        bench_return = self._bench_return(start, as_of)
        sector_returns = self._sector_returns(secs, tickers, start, as_of)
        rows_by_ticker = {r["ticker"]: r for _, r in secs.iterrows()}
        records = []
        count = 0
        for t in tickers:
            secs_row = rows_by_ticker.get(t)
            if secs_row is None:
                continue
            secs_row = dict(secs_row)
            sector = secs_row.get("sector") or ""
            ctx = self._context(t, secs_row, start, as_of, bench_return,
                                sector_returns.get(sector))
            out = flags.analyze(ctx, self.thresholds)
            for ind in out["indicators"]:
                records.append({"ticker": t, "name": ind["name"],
                                "category": ind["category"], "value": ind["value"],
                                "flag": ind["flag"]})
            count += 1
        df = pd.DataFrame(records, columns=["ticker", "name", "category", "value", "flag"])
        df.to_parquet(self.table_path, index=False)
        return count

    def _read_table(self) -> pd.DataFrame:
        if not os.path.exists(self.table_path):
            raise BadRequest("indicators table not built yet; run precompute()")
        return pd.read_parquet(self.table_path)

    def screen(self, flag_filters: dict[str, str], min_bullish: int = 0) -> list[dict]:
        df = self._read_table()
        out = []
        for ticker, g in df.groupby("ticker"):
            fmap = dict(zip(g["name"], g["flag"]))
            if not all(fmap.get(k) == v for k, v in flag_filters.items()):
                continue
            counts = g["flag"].value_counts().to_dict()
            tally = {k: int(counts.get(k, 0)) for k in ("bullish", "bearish", "neutral")}
            if tally["bullish"] < min_bullish:
                continue
            out.append({"ticker": str(ticker), "tally": tally})
        out.sort(key=lambda r: r["tally"]["bullish"], reverse=True)
        return out

    def catalog(self) -> list[dict]:
        return [{"name": c["name"], "category": c["category"],
                 "description": _DESCRIPTIONS.get(c["name"], ""),
                 "thresholds": self.thresholds.get(
                     _THRESH_KEY.get(c["name"], c["name"]), {})}
                for c in flags.catalog_names()]

    # tradeability filters — mirror EngineService's liquidity floor
    MIN_PRICE = 5.0
    MIN_DOLLAR_VOLUME = 1_000_000.0


# indicator name -> config threshold key (several indicators share a key)
_THRESH_KEY = {
    "macd": "momentum", "obv_slope": "momentum", "atr_pct": "bollinger",
    "rs_spy": "rs", "rs_sector": "rs",
}

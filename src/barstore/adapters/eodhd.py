import html
import logging

import requests
import pandas as pd

from ..redact import hide_tokens
from .base import DataSourceAdapter

logger = logging.getLogger(__name__)

BASE = "https://eodhd.com/api"

_EMPTY_VALUATION = {"pe": 0.0, "peg": 0.0, "pb": 0.0, "ps": 0.0, "ev_ebitda": 0.0,
                    "profit_margin": 0.0, "roe": 0.0, "dividend_yield": 0.0,
                    "eps": 0.0, "eps_est_next_year": 0.0, "analyst_target": 0.0}


def _split_to_ratio(text: str) -> float:
    # "4/1" -> 4.0 ; "1/10" -> 0.1
    num, den = text.split("/")
    return float(num) / float(den)


def _norm_type(eodhd_type: str) -> str:
    return "ETF" if "etf" in eodhd_type.lower() else "common"


_TIMING = {"BeforeMarket": "before", "AfterMarket": "after"}
EARNINGS_COLUMNS = ["ticker", "report_date", "period_end", "timing", "actual", "estimate"]
INSIDER_COLUMNS = ["ticker", "txn_date", "filing_date", "owner_cik", "owner_name",
                   "relationship", "code", "shares", "price"]
SENTIMENT_COLUMNS = ["ticker", "date", "count", "tone"]


def _num(x) -> float:
    try:
        return float(x) if x is not None else float("nan")
    except (TypeError, ValueError):
        return float("nan")


class EODHDAdapter(DataSourceAdapter):
    def __init__(self, api_token: str, http_get=requests.get):
        self.api_token = api_token
        self._get = http_get
        self.news_sink = None          # called with (ticker, articles) for every news answer

    def _json(self, path: str, **params):
        params.update({"api_token": self.api_token, "fmt": "json"})
        with hide_tokens():
            resp = self._get(f"{BASE}/{path}", params=params, timeout=60)
            resp.raise_for_status()
        return resp.json()

    def fetch_eod(self, symbol: str, start: str, end: str) -> pd.DataFrame:
        rows = self._json(f"eod/{symbol}.US", period="d", **{"from": start, "to": end})
        df = pd.DataFrame(rows)
        if df.empty:
            return pd.DataFrame(columns=["date", "open", "high", "low", "close", "volume"])
        return df[["date", "open", "high", "low", "close", "volume"]].copy()

    def fetch_eod_bulk(self, day: str, exchange: str = "US") -> pd.DataFrame:
        """All EOD bars for an exchange on one day in a SINGLE API call. Empty on a
        non-trading day. Used by the incremental updater so a daily refresh is ~1 call
        per day instead of one per ticker."""
        cols = ["ticker", "date", "open", "high", "low", "close", "volume"]
        rows = self._json(f"eod-bulk-last-day/{exchange}", date=day)
        df = pd.DataFrame(rows)
        if df.empty or "code" not in df.columns:
            return pd.DataFrame(columns=cols)
        return df.rename(columns={"code": "ticker"})[cols].copy()

    def fetch_actions_bulk(self, day: str, exchange: str = "US") -> pd.DataFrame:
        """Every split and dividend on an exchange with ex-date `day`, in two calls.
        Same shape and values as fetch_corporate_actions (split-adjusted dividend),
        plus the ticker — the daily updater's counterpart to fetch_eod_bulk."""
        cols = ["ticker", "ex_date", "type", "value"]
        out = []
        for s in self._json(f"eod-bulk-last-day/{exchange}", type="splits", date=day) or []:
            out.append({"ticker": s["code"], "ex_date": s["date"], "type": "split",
                        "value": _split_to_ratio(s["split"])})
        for d in self._json(f"eod-bulk-last-day/{exchange}", type="dividends", date=day) or []:
            out.append({"ticker": d["code"], "ex_date": d["date"], "type": "dividend",
                        "value": float(d["dividend"])})
        return pd.DataFrame(out, columns=cols)

    def fetch_corporate_actions(self, symbol: str) -> pd.DataFrame:
        out = []
        for d in self._json(f"div/{symbol}.US"):
            out.append({"ex_date": d["date"], "type": "dividend", "value": float(d["value"])})
        for s in self._json(f"splits/{symbol}.US"):
            out.append({"ex_date": s["date"], "type": "split", "value": _split_to_ratio(s["split"])})
        return pd.DataFrame(out, columns=["ex_date", "type", "value"])

    def fetch_etf_holdings(self, symbol: str) -> pd.DataFrame:
        """An ETF's current holdings with index weight as a fraction (0.08 = 8%).
        Rows without a ticker code (cash, futures) are dropped."""
        data = self._json(f"fundamentals/{symbol}.US", filter="ETF_Data::Holdings") or {}
        rows = [{"ticker": h.get("Code") or "", "name": h.get("Name") or "",
                 "sector": h.get("Sector") or "", "industry": h.get("Industry") or "",
                 "weight": float(h.get("Assets_%") or 0.0) / 100.0}
                for h in data.values()]
        df = pd.DataFrame(rows, columns=["ticker", "name", "sector", "industry", "weight"])
        return df[df["ticker"] != ""].reset_index(drop=True)

    def fetch_earnings_calendar(self, start: str, end: str) -> pd.DataFrame:
        """Every US earnings report with report_date in [start, end] — one request, any
        span (a full year is ~165k rows across all exchanges). `timing` is "before" /
        "after" the market, or None when the vendor does not say."""
        data = self._json("calendar/earnings", **{"from": start, "to": end}) or {}
        rows = []
        for r in data.get("earnings") or []:
            code = r.get("code") or ""
            if not code.endswith(".US"):
                continue
            rows.append({"ticker": code[:-3], "report_date": r.get("report_date"),
                         "period_end": r.get("date"),
                         "timing": _TIMING.get(r.get("before_after_market")),
                         "actual": _num(r.get("actual")), "estimate": _num(r.get("estimate"))})
        df = pd.DataFrame(rows, columns=EARNINGS_COLUMNS)
        if not df.empty:
            # Preserve None values in timing column by converting through explicit object Series
            timing_values = [None if pd.isna(v) else v for v in df["timing"]]
            df["timing"] = pd.Series(timing_values, index=df.index, dtype='object')
        return df

    def fetch_insider(self, start: str, end: str, ticker: str | None = None,
                      limit: int = 1000) -> pd.DataFrame:
        """Form 4 open-market purchases (code P) and sales (S) with transaction date in
        [start, end], newest first — for one ticker, or market-wide when `ticker` is None.
        The vendor caps a response at `limit` (max 1000) and ignores offset, so a result
        of exactly `limit` rows is truncated; callers split the window."""
        params = {"from": start, "to": end, "limit": limit}
        if ticker:
            params["code"] = f"{ticker}.US"
        rows = self._json("insider-transactions", **params) or []
        out = [{"ticker": r.get("code") or "",
                "txn_date": r.get("transactionDate") or r.get("date"),
                "filing_date": r.get("reportDate"),
                "owner_cik": str(r.get("ownerCik") or ""),
                "owner_name": r.get("ownerName") or "",
                "relationship": r.get("ownerRelationship") or "",
                "code": r.get("transactionCode") or "",
                "shares": _num(r.get("transactionAmount")),
                "price": _num(r.get("transactionPrice"))} for r in rows]
        return pd.DataFrame(out, columns=INSIDER_COLUMNS)

    def fetch_sentiment(self, tickers: list[str], start: str, end: str) -> pd.DataFrame:
        """Daily news count and tone (vendor `normalized`, -1..1) per ticker. Costs 5 calls
        per ticker whether batched or not; batching only saves round trips."""
        data = self._json("sentiments", s=",".join(f"{t}.US" for t in tickers),
                          **{"from": start, "to": end}) or {}
        if not isinstance(data, dict):
            return pd.DataFrame(columns=SENTIMENT_COLUMNS)
        rows = [{"ticker": code[:-3] if code.endswith(".US") else code, "date": r["date"],
                 "count": int(r.get("count") or 0), "tone": _num(r.get("normalized"))}
                for code, vals in data.items() for r in (vals or [])]
        return pd.DataFrame(rows, columns=SENTIMENT_COLUMNS)

    def api_usage(self) -> tuple[int, int]:
        """(API calls used today, daily limit) for this account."""
        from ..intraday.budget import used_today
        u = self._json("user")
        return used_today(u), int(u["dailyRateLimit"])

    def fetch_metadata(self, symbol: str) -> dict:
        # Fundamentals is a paid tier on EODHD. If the token lacks access (403)
        # or the symbol is missing/malformed (404), degrade to empty metadata
        # so the ingest can complete using universe-supplied name/exchange/type.
        # Caller (Ingestor) prefers non-empty values from this dict over its
        # universe-row fallback.
        try:
            data = self._json(f"fundamentals/{symbol}.US")
            g = data.get("General", {})
            highlights = data.get("Highlights", {})
            shares_stats = data.get("SharesStats", {})
            valuation = data.get("Valuation") or {}
            etf_data = data.get("ETF_Data") or {}
        except requests.exceptions.HTTPError as e:
            status = e.response.status_code if e.response is not None else None
            if status in (403, 404):
                logger.warning(
                    "EODHD fundamentals for %s returned %s; returning empty metadata",
                    symbol, status,
                )
                return {"name": "", "exchange": "", "type": "", "sector": "", "industry": "",
                        "market_cap": 0.0, "shares_outstanding": 0.0, **_EMPTY_VALUATION}
            raise
        # ETFs report AUM (ETF_Data.TotalAssets), not a market cap — use it as the
        # size proxy so ETFs are screenable by "market cap" alongside stocks.
        market_cap = float(highlights.get("MarketCapitalization") or 0.0)
        if market_cap <= 0.0:
            market_cap = float(etf_data.get("TotalAssets") or 0.0)
        return {
            "name": g.get("Name", symbol),
            "exchange": g.get("Exchange", ""),
            "type": _norm_type(g.get("Type", "")),
            "sector": g.get("Sector", ""),
            "industry": g.get("Industry", ""),
            "market_cap": market_cap,
            "shares_outstanding": float(shares_stats.get("SharesOutstanding") or 0.0),
            "pe": float(highlights.get("PERatio") or 0.0),
            "peg": float(highlights.get("PEGRatio") or 0.0),
            "pb": float(valuation.get("PriceBookMRQ") or 0.0),
            "ps": float(valuation.get("PriceSalesTTM") or 0.0),
            "ev_ebitda": float(valuation.get("EnterpriseValueEbitda") or 0.0),
            "profit_margin": float(highlights.get("ProfitMargin") or 0.0),
            "roe": float(highlights.get("ReturnOnEquityTTM") or 0.0),
            "dividend_yield": float(highlights.get("DividendYield") or 0.0),
            "eps": float(highlights.get("EarningsShare") or 0.0),
            "eps_est_next_year": float(highlights.get("EPSEstimateNextYear") or 0.0),
            "analyst_target": float(highlights.get("WallStreetTargetPrice") or 0.0),
        }

    def fetch_snapshot(self, symbols: list[str]) -> dict[str, float]:
        out = {}
        for s in symbols:
            data = self._json(f"real-time/{s}.US")
            out[s] = float(data["close"])
        return out

    def fetch_extended_quotes(self, tickers: list[str], batch: int = 50) -> pd.DataFrame:
        """Delayed quotes with extended-hours trades (`us-quote-delayed`, one API call per
        symbol, `batch` symbols per request): ticker, last (regular-session last trade),
        eth_price / eth_time (latest pre- or after-market trade, epoch seconds), eth_volume, bid, ask."""
        rows = []
        for i in range(0, len(tickers), batch):
            part = tickers[i:i + batch]
            data = (self._json("us-quote-delayed", s=",".join(f"{t}.US" for t in part))
                    or {}).get("data") or {}
            for code, q in data.items():
                eth_ms = q.get("ethTime")
                rows.append({"ticker": code.removesuffix(".US"),
                             "last": _num(q.get("lastTradePrice")),
                             "eth_price": _num(q.get("ethPrice")),
                             "eth_time": float(eth_ms) / 1000 if eth_ms else float("nan"),
                             "eth_volume": _num(q.get("ethVolume")),
                             "bid": _num(q.get("bidPrice")), "ask": _num(q.get("askPrice"))})
        return pd.DataFrame(rows, columns=["ticker", "last", "eth_price", "eth_time", "eth_volume",
                                           "bid", "ask"])

    def fetch_index_quote(self, symbol: str) -> dict | None:
        """Delayed quote of an index, currency or coin (`real-time`, one call): price, change since
        the previous close, epoch seconds. None when the vendor has no current value."""
        d = self._json(f"real-time/{symbol}") or {}
        try:
            return {"price": float(d["close"]), "change": float(d["change_p"]) / 100, "time": int(d["timestamp"])}
        except (KeyError, TypeError, ValueError):
            return None

    def fetch_news(self, ticker: str, start: str, limit: int = 20) -> list[dict]:
        """Articles naming `ticker` since `start`, newest first: date (UTC), title, link.
        5 API calls a request."""
        data = self._json("news", s=f"{ticker}.US", limit=limit, **{"from": start}) or []
        out = [{"date": str(a.get("date") or ""), "title": html.unescape(str(a.get("title") or "")),
                "link": str(a.get("link") or "")} for a in data if a.get("title")]
        if self.news_sink:
            more = [{"symbols": a.get("symbols"), "polarity": (a.get("sentiment") or {}).get("polarity")} for a in data if a.get("title")]
            self.news_sink(ticker, [{**x, **m} for x, m in zip(out, more)])
        return out

    def fetch_intraday(self, ticker: str, start: int, end: int, interval: str = "5m") -> pd.DataFrame:
        """Bars of the regular session between two epoch seconds: datetime (UTC), close. 5 API calls."""
        rows = self._json(f"intraday/{ticker}.US", interval=interval, **{"from": start, "to": end}) or []
        return pd.DataFrame(rows, columns=["datetime", "close"]).dropna()

    def fetch_economic_events(self, start: str, end: str, country: str = "US") -> pd.DataFrame:
        """Scheduled and released economic events in [start, end] (one request): date
        (exchange time as the vendor gives it), event, importance, actual, estimate,
        previous, unit."""
        data = self._json("economic-events", country=country, limit=1000,
                          **{"from": start, "to": end}) or []
        rows = [{"date": r.get("date"), "event": r.get("type"),
                 "importance": r.get("importance"), "actual": _num(r.get("actual")),
                 "estimate": _num(r.get("estimate")), "previous": _num(r.get("previous")),
                 "unit": r.get("unit") or ""} for r in data]
        return pd.DataFrame(rows, columns=["date", "event", "importance", "actual",
                                           "estimate", "previous", "unit"])

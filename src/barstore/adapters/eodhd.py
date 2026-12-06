import logging

import requests
import pandas as pd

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


class EODHDAdapter(DataSourceAdapter):
    def __init__(self, api_token: str, http_get=requests.get):
        self.api_token = api_token
        self._get = http_get

    def _json(self, path: str, **params):
        params.update({"api_token": self.api_token, "fmt": "json"})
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

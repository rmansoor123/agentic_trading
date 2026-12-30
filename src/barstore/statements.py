"""One vendor fundamentals reply -> one row of today's company facts and one row a reported quarter.
Quarters keep their filing date, so a test can use only what was public on the day."""
from __future__ import annotations

import math

FACTS = {"Highlights": {"eps": "EarningsShare", "eps_this_year": "EPSEstimateCurrentYear", "eps_next_year": "EPSEstimateNextYear", "target": "WallStreetTargetPrice", "book": "BookValue",
                        "profit_margin": "ProfitMargin", "operating_margin": "OperatingMarginTTM", "roe": "ReturnOnEquityTTM", "roa": "ReturnOnAssetsTTM", "sales_share": "RevenuePerShareTTM",
                        "sales_growth": "QuarterlyRevenueGrowthYOY", "last_quarter": "MostRecentQuarter",
                        "v_cap": "MarketCapitalization", "v_pe": "PERatio", "v_peg": "PEGRatio", "v_yield": "DividendYield"},
         "Valuation": {"ev": "EnterpriseValue", "ev_ebitda": "EnterpriseValueEbitda", "v_pb": "PriceBookMRQ", "v_ps": "PriceSalesTTM"},
         "SharesStats": {"shares": "SharesOutstanding", "short_float": "ShortPercentFloat", "insiders": "PercentInsiders", "institutions": "PercentInstitutions"},
         "SplitsDividends": {"dividend": "ForwardAnnualDividendRate", "payout": "PayoutRatio"}, "AnalystRatings": {"rating": "Rating"}}
QUARTER = {"Income_Statement": {"revenue": "totalRevenue", "gross_profit": "grossProfit", "operating_income": "operatingIncome", "ebitda": "ebitda", "interest": "interestExpense", "net_income": "netIncome"},
           "Cash_Flow": {"operating_cash": "totalCashFromOperatingActivities", "capex": "capitalExpenditures", "free_cash": "freeCashFlow", "dividends_paid": "dividendsPaid", "buybacks": "salePurchaseOfStock"},
           "Balance_Sheet": {"assets": "totalAssets", "liabilities": "totalLiab", "equity": "totalStockholderEquity", "cash": "cashAndShortTermInvestments", "debt": "shortLongTermDebtTotal", "net_debt": "netDebt",
                             "current_assets": "totalCurrentAssets", "current_liabilities": "totalCurrentLiabilities", "shares": "commonStockSharesOutstanding"}}
TEXT = ("last_quarter",)


def number(x) -> float | None:
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def facts(ticker: str, j: dict, fetched: str) -> dict:
    g = j.get("General") or {}
    out = {"ticker": ticker, "fetched": fetched, "name": g.get("Name") or "", "country": g.get("CountryISO") or "", "currency": currency(j)}
    for part, cols in FACTS.items():
        block = j.get(part) or {}
        for col, key in cols.items():
            out[col] = (block.get(key) or None) if col in TEXT else number(block.get(key))
    return out


def currency(j: dict) -> str:
    q = ((j.get("Financials") or {}).get("Income_Statement") or {})
    return q.get("currency_symbol") or next((v.get("currency_symbol") for v in (q.get("quarterly") or {}).values() if v.get("currency_symbol")), "") or ""


def quarters(ticker: str, j: dict) -> list[dict]:
    rows: dict[str, dict] = {}
    for part, cols in QUARTER.items():
        for end, v in (((j.get("Financials") or {}).get(part) or {}).get("quarterly") or {}).items():
            r = rows.setdefault(end, {"ticker": ticker, "quarter": end, "filed": None, "currency": v.get("currency_symbol") or ""})
            filed = v.get("filing_date")
            if filed and filed != "0000-00-00":      # the latest of the three statements: only then is all of it public
                r["filed"] = max(filed, r["filed"] or filed)
            r |= {col: number(v.get(key)) for col, key in cols.items()}
    blank = {c: None for cols in QUARTER.values() for c in cols}
    return [{**r, **{c: r.get(c) for c in blank}} for _, r in sorted(rows.items())]

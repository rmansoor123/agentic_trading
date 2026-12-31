"""Is the company growing? From quarterly statements, each used only from the session after it was filed."""
from __future__ import annotations

import pandas as pd

STALE = 200                                  # days: older than this and the last statement says nothing about today


def growth(quarters: pd.DataFrame, as_of: str) -> pd.DataFrame:
    """One row a ticker: quarter, filed, profit and sales against a year ago, quarters of the last four with higher profit, 12-month operating cash against
    the 12 months before, and `state`: growing, shrinking, mixed or unknown."""
    q = quarters[["ticker", "quarter", "filed", "revenue", "net_income", "operating_cash"]].copy()
    q["filed"] = q["filed"].astype(str).str[:10]
    q = q[q["filed"].str.match(r"\d{4}-") & (q["filed"] < as_of)].sort_values(["ticker", "quarter"]).drop_duplicates(["ticker", "quarter"], keep="last")
    g = q.groupby("ticker")
    q["revenue_before"], q["income_before"] = g["revenue"].shift(4), g["net_income"].shift(4)
    q["cash"] = g["operating_cash"].transform(lambda v: v.rolling(4).sum())
    q["cash_before"] = q.groupby("ticker")["cash"].shift(4)
    more, less = (q["net_income"] > q["income_before"]).astype(float), (q["net_income"] < q["income_before"]).astype(float)
    q["better"], q["worse"] = (x.groupby(q["ticker"]).transform(lambda v: v.rolling(4).sum()) for x in (more, less))
    x = q.groupby("ticker").tail(1).set_index("ticker")
    x = x[pd.to_datetime(as_of) - pd.to_datetime(x["filed"]) <= pd.Timedelta(days=STALE)].copy()
    known = x[["revenue", "revenue_before", "net_income", "income_before", "cash", "cash_before", "better"]].notna().all(axis=1)
    up = (x["revenue"] > x["revenue_before"]) & (x["net_income"] > x["income_before"]) & (x["net_income"] > 0) & (x["cash"] > x["cash_before"]) & (x["better"] >= 3)
    down = (x["revenue"] < x["revenue_before"]) & (x["net_income"] < x["income_before"]) & (x["cash"] < x["cash_before"]) & (x["worse"] >= 3)
    x["state"] = pd.Series("mixed", index=x.index).mask(up, "growing").mask(down, "shrinking").where(known, "unknown")
    return x

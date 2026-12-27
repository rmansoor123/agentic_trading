"""RK-LRG, RK-MID and RK-SML: company statements as they were public on the day, a four-part score, one index per size band.
Spec docs/superpowers/specs/2026-12-26-rk-bands-design.md. Timing, seats, buffer and index arithmetic are barstore.rk.index's."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from barstore.rk import index as X
from barstore.rk.pool import MIN_TURNOVER, capped


@dataclass(frozen=True)
class Band:
    name: str
    low: float
    high: float
    sizes: tuple[int, ...]
    fund: str
    dollars: float
    price: float


BANDS = (Band("RK-LRG", 15e9, np.inf, (99, 54, 27), "SPY", 20e6, 5.0), Band("RK-MID", 3e9, 15e9, (99, 54, 27), "MDY", 10e6, 5.0), Band("RK-SML", 5e8, 3e9, (99, 54, 27), "IWM", 3e6, 3.0))
PARTS = ("quality", "value", "growth", "momentum")
FLOWS = ("revenue", "gross_profit", "ebitda", "net_income", "free_cash")
STOCKS = ("assets", "equity", "net_debt", "shares")
SOONEST, USUAL_LAG, STALE = 15, 60, 270       # days
FINANCIAL = "Financial Services"
LIVE = ("index", "momentum", "worst")          # versions followed live on the Portfolio page


def statements(q: pd.DataFrame) -> pd.DataFrame:
    """One row a stock and quarter with four consecutive quarters: twelve-month sums, the same a year before, the balance sheet and
    `known`, the first day all of it was public."""
    q = q.drop_duplicates(["ticker", "quarter"], keep="last").sort_values(["ticker", "quarter"]).reset_index(drop=True)
    end, filed = pd.to_datetime(q["quarter"]), pd.to_datetime(q["filed"], errors="coerce")
    late = end + pd.Timedelta(days=USUAL_LAG)
    known = filed.where((filed - end).dt.days >= SOONEST, late)
    g = q.groupby("ticker")
    out = q[["ticker", "quarter"]].copy()
    out["known"] = known.groupby(q["ticker"]).cummax()
    year = (end - end.groupby(q["ticker"]).shift(3)).dt.days.between(255, 290)      # four quarters in a row
    two = (end - end.groupby(q["ticker"]).shift(7)).dt.days.between(620, 660)
    for k in FLOWS:
        s = g[k].transform(lambda x: x.rolling(4, min_periods=4).sum())
        out[k] = s.where(year)
        out[f"{k}_before"] = s.groupby(q["ticker"]).shift(4).where(two)
    for k in STOCKS[:-1]:
        out[k] = q[k]
    out["shares"] = g["shares"].transform(lambda x: x.where(x > 0).rolling(3, min_periods=1).median())
    return out[year & out["shares"].notna()].reset_index(drop=True)


def public_at(s: pd.DataFrame, day: str) -> pd.DataFrame:
    """The latest public statement of each stock at `day`, by ticker."""
    d = pd.Timestamp(day)
    x = s[(s["known"] <= d) & (pd.to_datetime(s["quarter"]) >= d - pd.Timedelta(days=STALE))]
    return x.sort_values("quarter").drop_duplicates("ticker", keep="last").set_index("ticker")


def in_band(band: Band, cap: pd.Series, price: pd.Series, dollars: pd.Series, scale: float) -> pd.Index:
    ok = (cap >= band.low * scale) & (cap < band.high * scale) & (price >= band.price) & (dollars >= band.dollars * scale) & (dollars * 252 >= MIN_TURNOVER * cap)
    return cap.index[ok.fillna(False)]


def parts(x: pd.DataFrame, cap: pd.Series, momentum: pd.Series, sector: pd.Series) -> pd.DataFrame:
    """Four percentile ranks (0 to 1, higher is better) inside each sector. A blank measure is skipped; a part with none is neutral."""
    fin = sector.eq(FINANCIAL)
    assets, equity = x["assets"].where(x["assets"] > 0), x["equity"].where(x["equity"] > 0)
    ev = (cap + x["net_debt"]).where(lambda v: v > 0)
    sales = x["revenue_before"].where(x["revenue_before"] > 0)
    m = {"quality": [(x["gross_profit"] / assets).mask(fin), (x["free_cash"] / assets).mask(fin), x["net_income"] / equity, (x["net_income"] / assets).where(fin)],
         "value": [x["net_income"] / cap, (x["free_cash"] / cap).mask(fin), (x["ebitda"] / ev).mask(fin), (equity / cap).where(fin)],
         "growth": [x["revenue"] / sales - 1, (x["net_income"] - x["net_income_before"]) / assets, ((x["gross_profit"] - x["gross_profit_before"]) / assets).mask(fin)],
         "momentum": [momentum]}

    def rank(v: pd.Series) -> pd.Series:
        return v.groupby(sector).rank(pct=True)
    out = pd.DataFrame({k: pd.concat([rank(v) for v in vs], axis=1).mean(axis=1) for k, vs in m.items()})
    return out.apply(rank).fillna(0.5)


def hold(score: pd.Series, cap: pd.Series, sector: pd.Series, n: int, held: set[str], weighting: str = "cap") -> pd.Series:
    return X.choose(X.Recipe("momentum", weighting, True), score, cap, sector, n, held)


def pool_weights(cap: pd.Series) -> pd.Series:
    return capped(cap.copy(), X.MAX_WEIGHT)

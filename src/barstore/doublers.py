"""What stocks looked like before they doubled in a year: signs known on the day, chance of doubling and of halving.
Spec docs/superpowers/specs/2026-12-26-themes-design.md (second step)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.rk import bands as B

MIN_PRICE, MIN_DOLLARS, AHEAD, HALF = 5.0, 5e6, 252, "2017-01-01"
LIFT, WINS = 1.5, 2 / 3
SMALL = 2e9
SIGNS = {
    "strong": "Up most over 6 months (top tenth)", "near_high": "Within 10% of its one-year high", "doubled": "Already doubled in the past year", "fallen": "50% or more below its one-year high",
    "money": "Dollars traded doubled", "sales30": "Sales up 30% or more", "speeding": "Sales growth speeding up", "margin": "Gross margin higher than a year ago", "turned": "Just turned profitable", "losing": "Losing money",
    "small": "Worth under $2 billion", "industry": "In a leading industry", "sales30_speeding": "Sales up 30%+ and speeding up", "sales30_speeding_high": "Sales up 30%+, speeding up, near its high", "sales30_speeding_industry": "Sales up 30%+, speeding up, leading industry"}


def growth(q: pd.DataFrame) -> pd.DataFrame:
    """One row a stock and quarter: sales growth on the year, the quarter before's, gross margin and profit against a year ago, and the first day it was public."""
    q = q.drop_duplicates(["ticker", "quarter"], keep="last").sort_values(["ticker", "quarter"]).reset_index(drop=True)
    end, filed, g = pd.to_datetime(q["quarter"]), pd.to_datetime(q["filed"], errors="coerce"), q.groupby("ticker")
    known = filed.where((filed - end).dt.days >= B.SOONEST, end + pd.Timedelta(days=B.USUAL_LAG))
    year = (end - g["quarter"].shift(4).pipe(pd.to_datetime)).dt.days.between(350, 380)
    last = (end - g["quarter"].shift(1).pipe(pd.to_datetime)).dt.days.between(80, 100)
    before = g["revenue"].shift(4).where(lambda v: v > 0)
    margin = (q["gross_profit"] / q["revenue"].where(q["revenue"] > 0))
    out = q[["ticker", "quarter"]].assign(known=known.groupby(q["ticker"]).cummax(), sales=(q["revenue"] / before - 1).where(year))
    out["sales_last"] = out.groupby("ticker")["sales"].shift(1).where(last)
    out["margin"] = (margin - margin.groupby(q["ticker"]).shift(4)).where(year)
    four = g["net_income"].transform(lambda x: x.rolling(4, min_periods=4).sum()).where((end - g["quarter"].shift(3).pipe(pd.to_datetime)).dt.days.between(255, 290))
    out["profit"], out["profit_last"] = four, four.groupby(q["ticker"]).shift(1).where(last)
    out["shares"] = g["shares"].transform(lambda x: x.where(x > 0).rolling(3, min_periods=1).median())
    return out


def snapshot_days(days: list[str]) -> list[str]:
    """The last session of each June and December that has a full year after it."""
    d = pd.Series(days[:-AHEAD])
    ends = d.groupby(d.str[:7]).max()
    return [x for m, x in ends.items() if m[5:] in ("06", "12") and x[8:] >= "24"]


def signs(day: str, w: dict, split_close: pd.DataFrame, known: pd.DataFrame, industry: pd.Series) -> pd.DataFrame:
    """stocks x signs, 1, 0 or blank where it cannot be judged. Uses nothing after `day`."""
    c = w["close"].loc[:day]
    i = len(c) - 1
    money = (w["raw_close"] * w["volume"]).loc[:day].iloc[-315:]
    ok = c.iloc[-252:].notna().sum() >= 245
    names = c.columns[ok & (w["raw_close"].loc[day] >= MIN_PRICE) & (money.iloc[-63:].median() >= MIN_DOLLARS)]
    now, c = c.iloc[i][names], c[names]
    r6, high = now / c.iloc[i - 126] - 1, c.iloc[-252:].max()
    x = B.public_at(known, day).reindex(names)
    lead = (c.iloc[i - 21] / c.iloc[i - 126] - 1).groupby(industry.reindex(names)).agg(["mean", "count"])
    lead = lead["mean"][lead["count"] >= 5].rank(pct=True)
    f = pd.DataFrame(index=names)

    def mark(name, test, valid):
        f[name] = test.astype(float).where(valid)
    mark("strong", r6.rank(pct=True) > 0.9, r6.notna())
    mark("near_high", now >= 0.9 * high, now.notna())
    mark("doubled", now >= 2 * c.iloc[i - 251], c.iloc[i - 251].notna())
    mark("fallen", now <= 0.5 * high, now.notna())
    m = money[names]
    mark("money", m.iloc[-63:].mean() >= 2 * m.iloc[:-63].mean(), m.iloc[:-63].notna().sum() >= 200)
    mark("sales30", x["sales"] >= 0.30, x["sales"].notna())
    mark("speeding", x["sales"] > x["sales_last"], x["sales"].notna() & x["sales_last"].notna())
    mark("margin", x["margin"] > 0, x["margin"].notna())
    mark("turned", (x["profit"] > 0) & (x["profit_last"] <= 0), x["profit"].notna() & x["profit_last"].notna())
    mark("losing", x["profit"] < 0, x["profit"].notna())
    cap = x["shares"] * split_close.loc[day].reindex(names)
    mark("small", cap < SMALL, cap.notna())
    place = industry.reindex(names).map(lead)
    mark("industry", place > 0.8, place.notna())
    for name, parts in (("sales30_speeding", ["sales30", "speeding"]), ("sales30_speeding_high", ["sales30", "speeding", "near_high"]), ("sales30_speeding_industry", ["sales30", "speeding", "industry"])):
        f[name] = f[parts].prod(axis=1, skipna=False)
    return f


def measure(rows: pd.DataFrame) -> list[dict]:
    """rows: one a stock and snapshot with `day`, `ahead` (12-month return) and the signs. Each sign against the stocks it could be judged on."""
    out = []
    for s in SIGNS:
        x = rows[rows[s].notna()]
        y, late = x[x[s] == 1], x["day"] >= HALF
        if len(y) < 50:
            out.append({"sign": s, "n": len(y), "useful": False})
            continue

        def chance(v, test):
            return float(test(v["ahead"]).mean()) if len(v) else np.nan

        def up(a):
            return a >= 1.0

        def down(a):
            return a <= -0.5
        lifts = [chance(y[m.reindex(y.index)], up) / chance(x[m], up) if chance(x[m], up) else np.nan for m in (~late, late)]
        gap = (y.groupby("day")["ahead"].mean() - x.groupby("day")["ahead"].mean()).dropna()
        wins = float((gap > 0).mean())
        out.append({"sign": s, "n": len(y), "a_time": len(y) / y["day"].nunique(), "double": chance(y, up), "base_double": chance(x, up), "halve": chance(y, down), "base_halve": chance(x, down), "mean": float(y["ahead"].mean()), "base_mean": float(x["ahead"].mean()),
                    "median": float(y["ahead"].median()), "base_median": float(x["ahead"].median()), "lifts": lifts, "wins": wins, "gap": float(gap.mean()), "useful": bool(min(lifts) >= LIFT and wins >= WINS)})
    return out

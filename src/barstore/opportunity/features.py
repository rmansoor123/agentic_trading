"""What was known about a stock at the close of a day. Every number is built only from prices up to that close, filings after they were public, and series on the day they came out.
tests/test_opportunity.py cuts the data off at a day and gets the same numbers as with all later data present.

WHAT: name -> (group, words, how to write it). Shares are ranks among the stocks that could be traded that day where the words say so."""
from __future__ import annotations

import numpy as np
import pandas as pd

MIN_PRICE, MIN_DOLLARS, MIN_DAYS = 5.0, 20e6, 63       # who counts as tradable; the dead companies of the test data were only collected down to $20M a day
WHAT = {
    # the market: the same for every stock of a day
    "m_spy_21": ("Market", "S&P 500 over 21 days", "pct"), "m_spy_63": ("Market", "S&P 500 over 63 days", "pct"), "m_spy_200": ("Market", "S&P 500 against its 200-day average", "pct"),
    "m_vol": ("Market", "Daily swings of the S&P 500, 21 days", "pct"), "m_above50": ("Market", "Share of stocks above their 50-day average", "share"), "m_above200": ("Market", "Share of stocks above their 200-day average", "share"),
    "m_vix": ("Market", "VIX", "num"), "m_rate_63": ("Market", "10-year yield, change over 63 days (points)", "num"), "m_dollar_63": ("Market", "Dollar index over 63 days", "pct"),
    "m_credit_63": ("Market", "Extra yield of weaker company bonds, change over 63 days (points)", "num"),
    # sector and industry
    "s_21": ("Sector", "Sector over 21 days", "pct"), "s_63": ("Sector", "Sector over 63 days", "pct"), "s_126": ("Sector", "Sector over 126 days", "pct"),
    "i_21": ("Industry", "Industry over 21 days", "pct"), "i_63": ("Industry", "Industry over 63 days", "pct"), "i_126": ("Industry", "Industry over 126 days", "pct"),
    "i_above50": ("Industry", "Share of the industry above its 50-day average", "share"),
    # the stock: strength
    "r_1": ("Strength", "Last day", "pct"), "r_5": ("Strength", "5 days", "pct"), "r_21": ("Strength", "21 days", "pct"), "r_63": ("Strength", "63 days", "pct"), "r_126": ("Strength", "126 days", "pct"),
    "r_252": ("Strength", "One year", "pct"), "mom": ("Strength", "One year without the last month", "pct"), "own_63": ("Strength", "63 days against its industry", "pts"),
    "rs_63": ("Strength", "Rank over 63 days", "share"), "rs_252": ("Strength", "Rank over one year", "share"),
    # the stock: trend and place
    "hi_252": ("Trend", "Below its one-year high", "pct"), "lo_252": ("Trend", "Above its one-year low", "pct"), "d_20": ("Trend", "Against its 20-day average", "pct"), "d_50": ("Trend", "Against its 50-day average", "pct"),
    "d_200": ("Trend", "Against its 200-day average", "pct"), "slope_50": ("Trend", "50-day average, change over 21 days", "pct"), "adx": ("Trend", "Trend strength (ADX)", "num"),
    # swings
    "vol_21": ("Swings", "Daily swings, 21 days", "pct"), "atr": ("Swings", "Average daily range", "pct"), "tight": ("Swings", "Width of the last 20 days against its half-year middle", "times"),
    "base_60": ("Swings", "Highest to lowest close of 60 days", "pct"), "max_21": ("Swings", "Largest daily rise in 21 days", "pct"), "min_21": ("Swings", "Largest daily fall in 21 days", "pct"),
    # volume and liquidity
    "v_1": ("Volume", "Volume against its 50-day average", "times"), "v_5": ("Volume", "5-day volume against its 50-day average", "times"), "v_trend": ("Volume", "Dollars traded, last month against half a year", "times"),
    "v_updown": ("Volume", "Share of 50 days' volume on rising days", "share"), "price": ("Liquidity", "Price", "usd"), "dollars": ("Liquidity", "Dollars traded a day", "usd"), "cost": ("Liquidity", "Assumed cost each way", "pct"),
    "listed": ("Liquidity", "Sessions since it began trading (up to 252)", "num"),
    # the company
    "cap": ("Company", "Market value", "usd"), "sales_g": ("Company", "Sales, change over a year", "pct"), "margin": ("Company", "Operating margin", "pct"), "profit_y": ("Company", "Profit against market value", "pct"),
    "cash_y": ("Company", "Free cash flow against market value", "pct"), "sales_y": ("Company", "Sales against market value", "times"), "gpa": ("Company", "Gross profit against assets", "share"), "shares_g": ("Company", "Share count, change over a year", "pct"),
    "filing_age": ("Company", "Sessions since the last filing", "num"),
    # catalysts
    "e_age": ("Catalyst", "Sessions since the last earnings report", "num"), "e_beat": ("Catalyst", "Last report against the estimate (1 beat, -1 missed)", "num"), "e_move": ("Catalyst", "Move on the last report", "pct"),
    "gap_big": ("Catalyst", "Sessions since a day of 10% or more on double volume", "num"), "ins_buy": ("Catalyst", "Insiders who bought in 21 days", "num"), "news_n": ("Catalyst", "News stories, last week against its usual", "times"),
    "news_tone": ("Catalyst", "News tone, last week", "num"),
    # positioning
    "si": ("Positioning", "Shares sold short, of all shares", "pct"), "si_days": ("Positioning", "Days of trading to buy them back", "num"), "si_chg": ("Positioning", "Shares sold short, last change", "pct"),
}
LIVING_ONLY = ("ins_buy", "news_n", "news_tone")        # no history for companies that no longer trade: never use them to judge a rule on the past


def eligible(D) -> pd.DataFrame:
    listed = D.o.notna().cumsum()
    return (D.raw > MIN_PRICE) & (D.dv > MIN_DOLLARS) & (listed >= MIN_DAYS)


def table(D, first: str = "2014-01-01", only: tuple | None = None) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    """One row for each stock and day that could be traded: ticker, date, sector, industry, the features. Also the row's session and stock numbers in D. D: system.detectors.Data."""
    D.ok = eligible(D)
    c, traded = D.c, D.o.notna()
    ok = D.ok.to_numpy(bool) & traded.to_numpy() & (np.array(D.I) >= first)[:, None]
    t, j = np.nonzero(ok)
    out = {}

    def put(name, x):
        if only is None or name in only:
            v = (x.to_numpy() if hasattr(x, "to_numpy") else np.asarray(x))[t, j].astype(np.float32)
            out[name] = np.where(np.isinf(v), np.nan, v).astype(np.float32)                       # sales up from nothing: no figure

    def day(name, x):
        if only is None or name in only:
            out[name] = np.asarray(x, float)[t].astype(np.float32)
    known = c.notna() & D.ok
    share = lambda x: x.where(known).sum(axis=1) / known.sum(axis=1).where(lambda n: n >= 50)
    spy = D.spy
    day("m_spy_21", spy / spy.shift(21) - 1); day("m_spy_63", spy / spy.shift(63) - 1); day("m_spy_200", spy / spy.rolling(200).mean() - 1); day("m_vol", spy.pct_change().rolling(21).std())
    up50, up200 = (c > D.s50).astype(float), (c > D.s200).astype(float)
    day("m_above50", share(up50)); day("m_above200", share(up200))
    vix, ten, dollar, credit = (D.macro(k) for k in ("VIX", "UST10Y", "DXY", "BAA_SPREAD"))
    day("m_vix", vix); day("m_rate_63", ten - ten.shift(63)); day("m_dollar_63", dollar / dollar.shift(63) - 1); day("m_credit_63", credit - credit.shift(63))
    R = {n: D.ret(n) for n in (1, 5, 21, 63, 126, 252)}
    sector, industry = D.ind_sector, D.ind
    for n in (21, 63, 126):
        put(f"s_{n}", _group(D, R[n], sector, 10)); put(f"i_{n}", _group(D, R[n], industry, 5))
    put("i_above50", _group(D, up50.where(c.notna()), industry, 5))
    for n, x in R.items():
        put(f"r_{n}", x)
    put("mom", c.shift(21) / c.shift(252) - 1); put("own_63", R[63] - _group(D, R[63], industry, 5)); put("rs_63", D.rank(R[63])); put("rs_252", D.rank(R[252]))
    span = 252
    hi, lo = c.rolling(span, min_periods=MIN_DAYS).max(), c.rolling(span, min_periods=MIN_DAYS).min()
    put("hi_252", c / hi - 1); put("lo_252", c / lo - 1); put("d_20", c / D.s20 - 1); put("d_50", c / D.s50 - 1); put("d_200", c / D.s200 - 1); put("slope_50", D.s50 / D.s50.shift(21) - 1); put("adx", D.adx)
    width = D.sd20 / D.s20
    put("vol_21", D.r1.rolling(21, min_periods=15).std()); put("atr", D.atr / c); put("tight", width / width.rolling(126, min_periods=MIN_DAYS).median()); put("base_60", D.hi(60) / D.lo(60) - 1)
    put("max_21", D.r1.rolling(21, min_periods=15).max()); put("min_21", D.r1.rolling(21, min_periods=15).min())
    usual = D.v.rolling(50, min_periods=30).mean()
    put("v_1", D.v / usual); put("v_5", D.v.rolling(5, min_periods=3).mean() / usual); put("v_trend", D.dv / D.dv.rolling(126, min_periods=MIN_DAYS).median())
    put("v_updown", D.v.where(D.r1 > 1e-6, 0.0).rolling(50, min_periods=30).sum() / D.v.rolling(50, min_periods=30).sum())
    from barstore.lab.engine import costs
    put("price", D.raw); put("dollars", D.dv); put("cost", costs(D.dv.to_numpy())); put("listed", traded.cumsum().clip(upper=252))
    cap = D.cap
    put("cap", cap); put("sales_g", D.fund("rev_g")); put("margin", D.fund("margin")); put("profit_y", D.of_value("t_net_income")); put("cash_y", D.of_value("t_free_cash")); put("sales_y", D.of_value("t_revenue"))
    put("gpa", D.fund("gpa")); put("shares_g", D.fund("sh_g"))
    f = D._filings
    put("filing_age", _since(D, f["d"].to_numpy(), f["ticker"].map(D.pos).to_numpy(), 130))
    near = D.near.to_numpy(bool)
    et, ej = np.nonzero(near)
    age = _since(D, et, ej, 130)
    put("e_age", age)
    held = lambda x: pd.DataFrame(np.where(near, x, np.nan)).ffill(limit=130).to_numpy()
    put("e_beat", held(D.beat.to_numpy())); put("e_move", held(D.rx.to_numpy()))
    bt, bj = np.nonzero(((D.rx.abs() >= .10) & (D.vr >= 2)).to_numpy())
    put("gap_big", _since(D, bt, bj, 252))
    if only is None or set(only) & {"ins_buy", "news_n", "news_tone", "si", "si_days", "si_chg"}:
        _flows(D, put)
    ids = pd.DataFrame({"ticker": np.array(D.cols, object)[j], "date": np.array(D.I, object)[t], "sector": np.array(sector, object)[j], "industry": np.array(industry, object)[j]})
    return pd.concat([ids, pd.DataFrame(out)], axis=1), t, j


def _group(D, x: pd.DataFrame, names: np.ndarray, least: int) -> pd.DataFrame:
    """The group's average over its tradable stocks, spread back to its stocks."""
    code, _ = pd.factorize(np.where(np.isin(names, ("", "Unknown")), None, names))
    v, k = np.where(D.ok.to_numpy(bool), x.to_numpy(float), np.nan), code.max() + 1
    good = np.isfinite(v)
    one = np.zeros((len(code), k))
    one[np.flatnonzero(code >= 0), code[code >= 0]] = 1
    total, n = np.where(good, v, 0) @ one, good.astype(float) @ one
    with np.errstate(all="ignore"):
        mean = np.where(n >= least, total / n, np.nan)
    return D.frame(np.where(code >= 0, mean[:, np.maximum(code, 0)], np.nan))


def _since(D, t, j, limit: int) -> np.ndarray:
    """Sessions since the last event of each stock, NaN after `limit`."""
    a = np.full((D.T, D.N), np.nan)
    a[t, j] = t
    a = pd.DataFrame(a).ffill(limit=limit).to_numpy()
    return np.arange(D.T)[:, None] - a


def _flows(D, put) -> None:
    I = np.array(D.I)
    s = D.read("flow/short_interest.parquet", columns=["settlement_date", "available_from", "ticker", "short_interest", "prev_short_interest", "finra_days_to_cover"])
    s = s[s["ticker"].isin(D.cols)].sort_values(["available_from", "settlement_date"])
    s["d"] = np.searchsorted(I, s["available_from"].astype(str).str[:10], side="left")
    s = s[(s["d"] < D.T) & (s["available_from"].astype(str) >= D.start)].drop_duplicates(["d", "ticker"], keep="last")
    s["chg"] = s["short_interest"] / s["prev_short_interest"].where(s["prev_short_interest"] > 0) - 1
    wide = lambda k: s.pivot(index="d", columns="ticker", values=k).reindex(index=range(D.T), columns=D.cols).ffill(limit=25).set_axis(D.idx).astype(float)
    ratio = wide("short_interest") / D.shares.where(D.shares > 0)
    put("si", ratio.where(ratio < 2)); put("si_days", wide("finra_days_to_cover")); put("si_chg", wide("chg").clip(-1, 10))
    b = D.read("insider.parquet", columns=["ticker", "filing_date", "txn_date", "owner_cik", "code", "shares", "price"])
    b = b[b["filing_date"].notna() & b["code"].eq("P") & b["ticker"].isin(D.cols) & (b["shares"] * b["price"] >= 25_000)]
    b["d"] = np.searchsorted(I, b["filing_date"].astype(str).str[:10], side="right")              # filed in the evening as a rule: known the next session
    b = b[(b["d"] < D.T) & (b["filing_date"].astype(str) >= D.start)].drop_duplicates(["ticker", "owner_cik", "d"])
    n = b.pivot_table(index="d", columns="ticker", values="shares", aggfunc="size").reindex(index=range(D.T), columns=D.cols).fillna(0).rolling(21, min_periods=1).sum().set_axis(D.idx)
    put("ins_buy", n.where(n.cummax() > 0))                                                      # never seen a purchase so far: not known, rather than none
    w = D.read("sentiment.parquet")
    w = w[w["ticker"].isin(D.cols)]
    w["d"] = np.searchsorted(I, w["date"].astype(str).str[:10], side="right")                      # a day's stories run into its evening
    w = w[w["d"] < D.T]
    w["w"] = w["count"] * w["tone"]
    g = w.groupby(["d", "ticker"])[["count", "w"]].sum()
    count, tone = (g[k].unstack().reindex(index=range(D.T), columns=D.cols) for k in ("count", "w"))
    week, usual = count.rolling(5, min_periods=1).sum(), count.fillna(0).rolling(63, min_periods=63).sum() / 63 * 5
    put("news_n", (week / usual.where(usual >= 1)).set_axis(D.idx)); put("news_tone", (tone.rolling(5, min_periods=1).sum() / week.where(week > 0)).set_axis(D.idx))

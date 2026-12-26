"""The built-in stock screens: plain rules on last night's prices and the companies' own filings. Filters, not tested signals."""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

from barstore.lab.trade_plans import rsi

UNITS = r"\bL\.?P\.?(?:\b|$)|\bLLC\b|\bL\.L\.C\.|Limited Partner|Common Units|Royalty Trust|Partners Units"
MIN_PRICE, MIN_DOLLARS, UNIT_PRICE, UNIT_DOLLARS = 5.0, 5e6, 2.0, 1e6


def universe(data_dir: str) -> list[str]:
    """Common stocks at $5+ trading $5M+ a day, partnerships, royalty trusts and REITs from $2 and $1M; biggest traders first."""
    s = pd.read_parquet(os.path.join(data_dir, "securities.parquet"), columns=["ticker", "name", "type", "industry"]).drop_duplicates("ticker").set_index("ticker")
    s = s[s["type"] == "common"]
    b = pd.read_parquet(os.path.join(data_dir, "bars.parquet"), columns=["ticker", "date", "close", "volume"], filters=[("date", ">=", _back(data_dir, 45))])
    b = b[b["ticker"].isin(s.index)].sort_values("date").groupby("ticker").tail(20)
    b = b[b.groupby("ticker")["date"].transform("max") >= b["date"].max()]
    px, money = b.groupby("ticker")["close"].last(), (b["close"] * b["volume"]).groupby(b["ticker"]).mean()
    unit = (s["name"].fillna("").str.contains(UNITS, regex=True) | s["industry"].fillna("").str.startswith("REIT")).reindex(px.index)
    ok = ((px >= MIN_PRICE) & (money >= MIN_DOLLARS)) | (unit & (px >= UNIT_PRICE) & (money >= UNIT_DOLLARS))
    return list(money[ok].sort_values(ascending=False).index)


def _back(data_dir: str, days: int) -> str:
    spy = pd.read_parquet(os.path.join(data_dir, "bars.parquet"), columns=["date"], filters=[("ticker", "==", "SPY")])["date"].astype(str).max()
    return (pd.Timestamp(spy) - pd.Timedelta(days=days)).strftime("%Y-%m-%d")


def dividend_record(d: pd.DataFrame, as_of: str) -> pd.DataFrame:
    """By ticker from split-adjusted dividends (ticker, ex_date, value): raises (years in a row the regular yearly total rose, to the
    last full year), growth5 (a year, over five), no_cut (years in a row without a cut). One-off specials are left out."""
    d = d[d["ex_date"].astype(str) <= as_of].assign(year=lambda x: x["ex_date"].astype(str).str[:4].astype(int))
    typical = d.groupby(["ticker", "year"])["value"].transform("median")
    d = d[d["value"] <= 2.5 * typical]
    y = d.groupby(["ticker", "year"])["value"].sum().unstack("year")
    last = int(as_of[:4]) - (as_of[5:] < "12-15")    # a year counts once its payments are in
    y = y.reindex(columns=range(last - 25, last + 1))
    up, held = y > y.shift(1, axis=1) * 1.001, y >= y.shift(1, axis=1) * 0.97      # rounding is not a cut

    def run(ok):
        back = ok.iloc[:, ::-1].to_numpy()
        return pd.Series(np.where(back.all(axis=1), back.shape[1], (~back).argmax(axis=1)), index=ok.index)
    return pd.DataFrame({"raises": run(up), "no_cut": run(held), "growth5": (y[last] / y[last - 5]) ** 0.2 - 1})


def quarter_facts(q: pd.DataFrame) -> pd.DataFrame:
    """By ticker, from the last eight reported quarters: twelve-month sums, their growth, and the latest balance sheet."""
    q = q.sort_values(["ticker", "quarter"])
    back = q.groupby("ticker").cumcount(ascending=False)
    flows = ["revenue", "net_income", "ebitda", "interest", "operating_cash", "free_cash", "dividends_paid"]
    now = q[back < 4].groupby("ticker")[flows].sum(min_count=4)
    n = q.groupby("ticker").size()
    before = q[(back >= 4) & (back < 8)].groupby("ticker")[flows].sum(min_count=4)
    out = now.add_suffix("_12m")
    out["sales_growth_12m"] = (now["revenue"] / before["revenue"].where(before["revenue"] > 0) - 1).where(n >= 8)
    out["cash_flow_growth"] = (now["free_cash"] / before["free_cash"].where(before["free_cash"] > 0) - 1).where(n >= 8)
    return out.join(q[back == 0].set_index("ticker")[["net_debt", "equity", "current_assets", "current_liabilities", "shares"]].rename(columns={"shares": "shares_filed"}))


def earnings_facts(e: pd.DataFrame, as_of: str) -> pd.DataFrame:
    """By ticker: earnings a share against a year earlier in the last two reported quarters, and beats in the last four."""
    e = e[(e["report_date"].astype(str) <= as_of) & e["actual"].notna()].sort_values(["ticker", "period_end"]).drop_duplicates(["ticker", "period_end"], keep="last")
    k = e.groupby("ticker").cumcount(ascending=False)
    a = e.assign(k=k)[k < 6].pivot(index="ticker", columns="k", values="actual").reindex(columns=range(6))
    x = e.assign(k=k, beat=(e["actual"] > e["estimate"]).where(e["estimate"].notna()))
    return pd.DataFrame({"eps_growth_q": a[0] / a[4].where(a[4] > 0) - 1, "eps_growth_prev": a[1] / a[5].where(a[5] > 0) - 1,
                         "beats": x[x["k"] < 4].groupby("ticker")["beat"].sum(min_count=4).astype("float64")})


def table(w: dict, spy: pd.Series, secs: pd.DataFrame, facts: pd.DataFrame, quarters: pd.DataFrame, earnings: pd.DataFrame, dividends: pd.DataFrame) -> pd.DataFrame:
    """One row a stock with every number the screens use, on the last close of `w` (lab.fast_bars tables)."""
    c, day = w["close"], str(w["close"].index[-1])
    px = c.iloc[-1]

    def back(n):
        return px / c.iloc[-1 - n] - 1
    x = pd.DataFrame({"close": w["raw_close"].iloc[-1], "money": (w["raw_close"] * w["volume"]).tail(20).mean(), "d5": back(5), "m1": back(21), "m3": back(63), "m6": back(126), "y1": back(252),
                      "mom": c.iloc[-22] / c.iloc[-253] - 1, "off_high": px / w["high"].tail(252).max() - 1, "off_low": px / w["low"].tail(252).min() - 1, "off_high20": px / c.tail(20).max() - 1,
                      "v20": px / c.tail(20).mean() - 1, "v50": px / c.tail(50).mean() - 1, "v200": px / c.tail(200).mean() - 1, "rsi": rsi(c, 14).iloc[-1]})
    x["up50"] = c.tail(50).mean() / c.iloc[-60:-10].mean() - 1
    move, vol = c.pct_change(fill_method=None).tail(20), (w["raw_close"] * w["volume"]).tail(20)
    x["volume_lean"] = vol.where(move > 0).sum() / vol.where(move < 0).sum().replace(0, np.nan)
    for k, n in (("m1", 21), ("m3", 63), ("m6", 126), ("y1", 252)):
        x[f"spy_{k}"] = x[k] - (spy.iloc[-1] / spy.iloc[-1 - n] - 1)
    x = x.join(secs[["name", "sector", "industry", "market_cap"]]).join(facts.drop(columns=["name"], errors="ignore")).join(quarter_facts(quarters)).join(earnings_facts(earnings, day)).join(dividend_record(dividends, day))
    usd = x["currency"].eq("USD")                    # statements in another money cannot be set against a dollar price
    fin, positive = x["sector"].eq("Financial Services"), lambda s: s.where(s > 0)
    # company value: shares x price, checked against the vendor's own total. A second share class or a depositary receipt breaks the
    # simple sum, so then the filed share count is tried; if neither fits, only the stored size is used and no ratio is built on it.
    value = pd.Series(np.nan, index=x.index)
    for shares in (x["shares"], x["shares_filed"]):
        cap = positive(shares) * x["close"]
        fits = ((cap + x["net_debt"]) / positive(x["ev"])).between(*FITS) if not fin.all() else True
        value = value.fillna(cap.where(fits | (fin & (cap / positive(x["market_cap"])).between(*FITS))))
    x["cap"] = value.where(usd).fillna(positive(x["market_cap"]))
    sure = value.notna() & usd
    # a forecast still in pre-split dollars makes a P/E under 2
    x["eps_next_year"] = x["eps_next_year"].mask(x["eps_next_year"] > x["close"] / 2)
    x["target"] = x["target"].mask(x["target"] > x["close"] * 4)
    x["pe"], x["pe_next"] = x["close"] / positive(x["eps"]), x["close"] / positive(x["eps_next_year"])
    x["pb"], x["ps"] = x["close"] / positive(x["book"]), x["close"] / positive(x["sales_share"])
    x["ev_ebitda"] = positive(x["cap"] + x["net_debt"]) / positive(x["ebitda_12m"])
    x["cash_yield"], x["debt_ebitda"] = x["free_cash_12m"] / x["cap"], x["net_debt"] / positive(x["ebitda_12m"])
    x.loc[~sure, ["ev_ebitda", "cash_yield"]] = np.nan
    x.loc[~usd, ["pe", "pe_next", "pb", "ps", "ev_ebitda", "cash_yield"]] = np.nan
    x.loc[fin, ["ev_ebitda", "cash_yield", "debt_ebitda"]] = np.nan      # a bank's debt is its raw material
    x["yield"] = (x["dividend"] / x["close"]).where(lambda s: s.between(0, 0.5))
    x["covered"] = x["operating_cash_12m"] / positive(x["dividends_paid_12m"].abs())
    x["upside"] = (x["target"] / x["close"] - 1).where(usd & (x["target"] > 0))
    x["eps_ahead"] = (x["eps_next_year"] / positive(x["eps_this_year"]) - 1)
    for k in ("pe", "pe_next", "ev_ebitda", "pb", "ps"):
        mid = x[k].groupby(x["sector"]).transform("median")
        x[f"{k}_vs"] = x[k] / mid - 1                # -0.30: 30% cheaper than the middle of its sector
    name, ind = x["name"].fillna(""), x["industry"].fillna("")
    kind = pd.Series(np.select([name.str.contains("Royalty Trust|Royalty Tr"), name.str.contains(UNITS, regex=True), ind.str.startswith("REIT")], ["Royalty trust", "Partnership", "REIT"], ""), index=x.index)
    x["kind"] = kind.mask(kind.eq("") & name.str.contains("LLC"), "LLC")
    return x


def _rank(x: pd.DataFrame, good: list[str], low: list[str] = ()) -> pd.Series:
    """Average place among those that passed: high is good for `good`, low is good for `low`."""
    r = [x[k].rank(pct=True) for k in good] + [(-x[k]).rank(pct=True) for k in low]
    return pd.concat(r, axis=1).mean(axis=1)


def _count(x: pd.DataFrame, tests: list[pd.Series]) -> pd.Series:
    return sum(t.fillna(False).astype(int) for t in tests)


# id: (name, side, rule in words, columns shown, picks(table) -> bool, order(table of picks) -> score)
SCREENS: dict[str, tuple] = {
    "bargains": ("Big Buys / Best Bargains", "buy", "Large, very profitable companies on sale: $10B+, return on equity 15%+, cash flow positive, 15 to 50% below their one-year high, cheaper than their sector on next year's earnings, and analysts see 15%+ upside.",
                 ["off_high", "pe_next", "pe_next_vs", "roe", "cash_yield", "upside"],
                 lambda x: (x["cap"] >= 10e9) & (x["roe"] >= 0.15) & ((x["free_cash_12m"] > 0) | x["sector"].eq("Financial Services")) & x["off_high"].between(-0.50, -0.15) & (x["pe_next_vs"] < 0) & (x["upside"] >= 0.15) & (x["eps_ahead"] > 0),
                 lambda x: _rank(x, ["upside", "roe"], ["pe_next_vs", "off_high"])),
    "bull": ("Bull Ride, Short Term", "buy", "Strong right now: above the 20-, 50- and 200-day averages, within 5% of the 20-day high, 3%+ ahead of the S&P 500 over one month and ahead over three, half again as much money on up days as on down days, RSI 55 to 75, $20M+ a day. A stock that doubled in a month is a spike, not a ride, and is left out.",
             ["d5", "m1", "spy_m1", "spy_m3", "rsi", "volume_lean"],
             lambda x: (x["money"] >= 20e6) & (x["v20"] > 0) & (x["v50"] > 0) & (x["v200"] > 0) & (x["off_high20"] >= -0.05) & (x["spy_m1"] >= 0.03) & (x["m1"] < 1) & (x["spy_m3"] > 0) & (x["volume_lean"] >= 1.5) & x["rsi"].between(55, 75),
             lambda x: _rank(x, ["spy_m1", "spy_m3", "volume_lean"])),
    "deep_value": ("Deep Value", "buy", "Cheap on several measures at once: at least three of P/E under 10, price under book, enterprise value under 7 times EBITDA, cash flow yield over 8%, price under half of sales. Profitable, $500M+, debt under 4 times EBITDA.",
                   ["pe", "pb", "ev_ebitda", "cash_yield", "ps", "debt_ebitda"],
                   lambda x: (x["cap"] >= 5e8) & (x["eps"] > 0) & ~(x["debt_ebitda"] > 4) & (_count(x, [x["pe"] < 10, x["pb"] < 1, x["ev_ebitda"] < 7, x["cash_yield"] > 0.08, x["ps"] < 0.5]) >= 3),
                   lambda x: _rank(x, ["cash_yield"], ["pe", "pb", "ev_ebitda"])),
    "bottom": ("Bottom Fishing", "buy", "Beaten down but turning: 40%+ below the one-year high, 10%+ off the low, back above the 50-day average, up over one month, RSI over 50, and making money (earnings or cash flow).",
               ["off_high", "off_low", "m1", "v50", "rsi", "pe_next"],
               lambda x: (x["cap"] >= 5e8) & (x["off_high"] <= -0.40) & (x["off_low"] >= 0.10) & (x["v50"] > 0) & (x["m1"] > 0) & (x["rsi"] > 50) & ((x["eps"] > 0) | (x["free_cash_12m"] > 0)) & ~(x["debt_ebitda"] > 5),
               lambda x: _rank(x, ["cash_yield", "volume_lean"], ["off_high", "pe_next"])),
    "quality_dividend": ("High-Quality Dividend Payers", "buy", "Dividends you can rely on: 2 to 7% yield, no cut in 10 years, 65% or less of earnings paid out, return on equity 12%+, debt under 3 times EBITDA, $5B+.",
                         ["yield", "payout", "no_cut", "growth5", "roe", "debt_ebitda"],
                         lambda x: (x["cap"] >= 5e9) & x["yield"].between(0.02, 0.07) & (x["no_cut"] >= 10) & x["payout"].between(0.01, 0.65) & (x["roe"] >= 0.12) & ~(x["debt_ebitda"] > 3) & x["kind"].eq(""),
                         lambda x: _rank(x, ["yield", "roe", "growth5"], ["payout"])),
    "dividend_growers": ("Dividend Growers", "buy", "Raising the dividend every year: 8 or more raises in a row, 7%+ growth a year over five years, 65% or less of earnings paid out, yield 0.75%+, $2B+.",
                         ["yield", "raises", "growth5", "payout", "eps_ahead", "pe_next"],
                         lambda x: (x["cap"] >= 2e9) & (x["raises"] >= 8) & (x["growth5"] >= 0.07) & x["payout"].between(0.01, 0.65) & (x["yield"] >= 0.0075) & (x["eps"] > 0),
                         lambda x: _rank(x, ["growth5", "raises", "yield"])),
    "units": ("High-Yield Unit Trusts (LP, LLC, RT)", "buy", "Partnerships, LLCs, royalty trusts and REITs yielding 6%+ with cash flow that covers the payout. Partnerships send a K-1 tax form, and royalty trust payouts rise and fall with oil and gas prices.",
              ["kind", "yield", "covered", "no_cut", "debt_ebitda", "y1"],
              lambda x: x["kind"].ne("") & (x["yield"] >= 0.06) & ((x["covered"] >= 1.0) | (x["kind"].eq("Royalty trust") & x["covered"].isna())),
              lambda x: _rank(x, ["yield", "covered", "no_cut"])),
    "undervalued": ("Undervalued Stocks", "buy", "Good companies priced below their peers: 20%+ cheaper than the middle of their sector on at least three of P/E, next year's P/E, EV/EBITDA, price to book and price to sales, with return on equity 10%+, sales not shrinking, and analysts seeing 10%+ upside. $2B+.",
                    ["pe", "pe_vs", "pe_next_vs", "ev_ebitda_vs", "roe", "sales_growth"],
                    lambda x: (x["cap"] >= 2e9) & (x["roe"] >= 0.10) & (x["sales_growth"] >= 0) & (x["eps_ahead"] > -0.05) & (x["upside"] >= 0.10) & (_count(x, [x[f"{k}_vs"] <= -0.20 for k in ("pe", "pe_next", "ev_ebitda", "pb", "ps")]) >= 3),
                    lambda x: _rank(x, ["roe", "upside"], ["pe_vs", "pe_next_vs", "ev_ebitda_vs"])),
    "earnings_momentum": ("Earnings Growth Momentum", "buy", "Profits growing fast: earnings a share up 25%+ on the year and faster than the quarter before, sales up 10%+, beat estimates in at least 3 of the last 4 quarters, above the 50-day average.",
                          ["eps_growth_q", "eps_growth_prev", "sales_growth", "beats", "pe_next", "spy_m3"],
                          lambda x: (x["cap"] >= 1e9) & (x["eps_growth_q"] >= 0.25) & (x["eps_growth_q"] > x["eps_growth_prev"]) & (x["sales_growth"] >= 0.10) & (x["beats"] >= 3) & (x["v50"] > 0),
                          lambda x: _rank(x.assign(g=x["eps_growth_q"].clip(upper=3)), ["g", "sales_growth", "spy_m3"])),
    "price_momentum": ("Price Performance Momentum", "buy", "The market's leaders: top tenth by return from 12 months ago to 1 month ago, above the 50- and 200-day averages, within 15% of the one-year high, $10M+ a day.",
                       ["mom", "m3", "m6", "y1", "off_high", "v200"],
                       lambda x: (x["money"] >= 10e6) & (x["mom"].where(x["money"] >= 10e6).rank(pct=True) >= 0.9) & (x["v50"] > 0) & (x["v200"] > 0) & (x["off_high"] >= -0.15),
                       lambda x: _rank(x, ["mom", "m6"])),
    "large_vs_spy": ("Large Caps Beating the S&P 500", "buy", "Companies of $10B+ ahead of SPY over 1, 3, 6 and 12 months, all four.",
                     ["cap", "spy_m1", "spy_m3", "spy_m6", "spy_y1", "off_high"],
                     lambda x: (x["cap"] >= 10e9) & (x[["spy_m1", "spy_m3", "spy_m6", "spy_y1"]] > 0).all(axis=1),
                     lambda x: _rank(x, ["spy_m1", "spy_m3", "spy_m6", "spy_y1"])),
    "overpriced": ("Overpriced", "short", "The mirror of Undervalued: 50%+ dearer than the middle of their sector on at least three measures, with shrinking sales or falling earnings, $2B+ and below the 50-day average.",
                   ["pe_next", "pe_next_vs", "ev_ebitda_vs", "ps_vs", "sales_growth", "m3"],
                   lambda x: (x["cap"] >= 2e9) & (x["v50"] < 0) & ((x["sales_growth"] < 0) | (x["eps_growth_q"] < 0)) & (_count(x, [x[f"{k}_vs"] >= 0.50 for k in ("pe", "pe_next", "ev_ebitda", "pb", "ps")]) >= 3),
                   lambda x: _rank(x, ["pe_next_vs", "ps_vs"], ["sales_growth", "m3"])),
    "falling": ("Falling Momentum", "short", "The market's laggards: bottom tenth by return from 12 months ago to 1 month ago, below the 50- and 200-day averages, behind the S&P 500 over one and three months, $20M+ a day.",
                ["mom", "m1", "m3", "spy_m3", "v200", "short_float"],
                lambda x: (x["money"] >= 20e6) & (x["mom"].where(x["money"] >= 10e6).rank(pct=True) <= 0.1) & (x["v50"] < 0) & (x["v200"] < 0) & (x["spy_m1"] < 0) & (x["spy_m3"] < 0),
                lambda x: _rank(x, [], ["mom", "spy_m3"])),
    "shrinking": ("Shrinking Earnings", "short", "Profits falling: earnings a share down 20%+ on the year, sales down, at least 2 misses in the last 4 quarters, below the 50-day average, $1B+.",
                  ["eps_growth_q", "sales_growth", "beats", "pe_next", "m3", "short_float"],
                  lambda x: (x["cap"] >= 1e9) & (x["eps_growth_q"] <= -0.20) & (x["sales_growth"] < 0) & (x["beats"] <= 2) & (x["v50"] < 0),
                  lambda x: _rank(x, [], ["eps_growth_q", "sales_growth", "m3"])),
    "dividend_risk": ("Dividends at Risk", "short", "Payouts that may be cut: 4%+ yield that operating cash flow does not cover after investment, paying out over 90% of earnings or losing money, with debt over 3 times EBITDA. $1B+, funds and trusts left out.",
                      ["yield", "payout", "cash_yield", "debt_ebitda", "no_cut", "m3"],
                      lambda x: (x["cap"] >= 1e9) & (x["yield"] >= 0.04) & (x["cash_yield"] < x["yield"]) & ((x["payout"] > 0.9) | (x["eps"] <= 0)) & (x["debt_ebitda"] > 3) & x["kind"].eq(""),
                      lambda x: _rank(x, ["yield", "debt_ebitda"], ["cash_yield", "m3"])),
    "large_behind": ("Large Caps Behind the S&P 500", "short", "Companies of $10B+ behind SPY over 1, 3, 6 and 12 months, all four, and below the 200-day average.",
                     ["cap", "spy_m1", "spy_m3", "spy_m6", "spy_y1", "v200"],
                     lambda x: (x["cap"] >= 10e9) & (x[["spy_m1", "spy_m3", "spy_m6", "spy_y1"]] < 0).all(axis=1) & (x["v200"] < 0),
                     lambda x: _rank(x, [], ["spy_m1", "spy_m3", "spy_m6", "spy_y1"])),
}
FITS = (0.6, 1.6)
BAD_MOVE = 5.0                                       # up fivefold or down 80% in a day is nearly always a missed split


def suspicious(w: dict) -> list[str]:
    c = w["close"].tail(253).ffill()
    r = c / c.shift(1)
    return list(c.columns[((r >= BAD_MOVE) | (r <= 1 / BAD_MOVE)).any()])


def run(x: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """{screen id: the stocks that pass, best first, with a score}."""
    out = {}
    for k, (_, _, _, _, picks, order) in SCREENS.items():
        hit = x[picks(x).fillna(False).astype(bool)]
        score = order(hit) if len(hit) else pd.Series(dtype=float)
        out[k] = hit.assign(score=score).sort_values(["score", "money"], ascending=False, kind="stable")
    return out

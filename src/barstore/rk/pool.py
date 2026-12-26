"""The pool the RK indices choose from: US-listed companies worth $5B+ that trade like it.

Market cap = split-adjusted close x TODAY's share count (no history of share counts is stored).
That is wrong for small companies that later issued huge numbers of shares: after reverse splits
a $20M shipping stock of 2010 looks like the largest company in the world. A real $5B company
trades: the pool therefore also needs $20M+ a day and a yearly turnover of at least 10% of that
market cap, which a mis-sized company cannot show.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import pandas as pd

MIN_CAP = 5e9
MIN_PRICE = 5.0
MIN_DOLLAR_VOLUME = 20e6
MIN_TURNOVER = 0.10
MIN_HISTORY = 252
RET_CLIP = (-0.9, 0.5)          # daily; a $5B company up 50% in a day is a data error or a one-off

JUMP = 0.35                     # a move this big on ordinary volume is a missed or misdated split
JUMP_VOLUME = 3.0
# today's share count belongs to a different company than most of the ticker's price history
EXCLUDED = frozenset({"SKYD", "TMS"})

NOT_COMMON = re.compile(r"preferred|preference|\bnotes?\b|debenture|warrant|\brights?\b|1/\d"
                        r"|interest in a|\bbond|\d%\s", re.I)
_CLASS = re.compile(r"\b(class|series) [a-z]\b", re.I)


@dataclass(frozen=True)
class Prices:
    """Wide tables, dates x tickers. `close` is split- and dividend-adjusted."""
    close: pd.DataFrame
    split_close: pd.DataFrame
    dollar_volume: pd.DataFrame


def is_common(names: pd.Series) -> pd.Series:
    return ~names.fillna("").map(lambda n: bool(NOT_COMMON.search(n)))


def company_of(securities: pd.DataFrame) -> pd.Series:
    """ticker -> company key; share classes of one company share a key."""
    s = securities.drop_duplicates("ticker").set_index("ticker")["name"].fillna("")
    base = s.map(lambda n: re.split(r"\bclass\b|\bseries\b|\s-\s", n, flags=re.I)[0].strip(" ,-.").lower())
    multi = s.map(lambda n: bool(_CLASS.search(n))) & (base != "")
    return base.where(multi, "ticker:" + s.index.to_series())


def clean_returns(p: Prices) -> pd.DataFrame:
    """Daily total returns. Unknown (blank), not extreme, when an adjusted price is not positive (a
    payout recorded larger than the price) or a big jump came on ordinary share volume."""
    c = p.close.where(p.close > 0)
    r = c / c.shift(1) - 1.0
    volume = p.dollar_volume / p.split_close.where(p.split_close > 0)
    usual = volume.shift(1).rolling(63, min_periods=20).median()
    return r.mask((r.abs() > JUMP) & (volume < JUMP_VOLUME * usual)).clip(*RET_CLIP)


def levels(p: Prices, ret: pd.DataFrame) -> pd.DataFrame:
    """A total-return level per stock from the cleaned returns, blank where there is no price."""
    return (1.0 + ret.fillna(0.0)).cumprod().where(p.close.notna())


def market_cap(p: Prices, shares: pd.Series | pd.DataFrame) -> pd.DataFrame:
    """`shares`: one count per ticker (today's), or a dates x tickers table (`shares_known`)."""
    if isinstance(shares, pd.DataFrame):
        return p.split_close * shares.reindex(index=p.split_close.index, columns=p.split_close.columns)
    return p.split_close * shares.reindex(p.split_close.columns)


REPORT_LAG_DAYS = 60


def shares_known(history: pd.DataFrame, days, today: pd.Series) -> pd.DataFrame:
    """Share count per day as filings had shown it by then, on today's split basis. `history`
    (ticker, quarter_end, shares) counts REPORT_LAG_DAYS after the quarter; the middle of the last
    three quarters is used, so one mistyped quarter does not resize a company. Before the first
    filing its first count is used, and `today` where there is no history."""
    h = history[history["shares"] > 0].drop_duplicates(["ticker", "quarter_end"], keep="last")
    w = h.pivot(index="quarter_end", columns="ticker", values="shares").sort_index()
    w = w.apply(lambda s: s.dropna().rolling(3, min_periods=1).median()).sort_index()
    w.index = (pd.to_datetime(w.index) + pd.Timedelta(days=REPORT_LAG_DAYS)).strftime("%Y-%m-%d")
    days = pd.Index(days)
    out = w.reindex(w.index.union(days)).ffill().reindex(days).bfill()
    for t in today.index.difference(out.columns):
        out[t] = float(today[t])
    return out.reindex(columns=today.index)


def eligible(p: Prices, shares: pd.Series, company: pd.Series) -> pd.DataFrame:
    """Which names are in the pool at each close, from data up to that close. Of a company's
    share classes only the most traded stays."""
    cap = market_cap(p, shares)
    dv = p.dollar_volume.rolling(63, min_periods=42).median()
    ok = ((cap >= MIN_CAP) & (p.split_close >= MIN_PRICE) & (p.close > 0) & (dv >= MIN_DOLLAR_VOLUME)
          & (dv * 252 >= MIN_TURNOVER * cap)
          & (p.close.notna().rolling(MIN_HISTORY, min_periods=1).sum() >= MIN_HISTORY * 0.98))
    ok[[t for t in EXCLUDED if t in ok.columns]] = False
    key = company.reindex(ok.columns)
    for _, group in key.groupby(key):
        if len(group) > 1:
            t = list(group.index)
            d = dv[t].where(ok[t])
            best = d.rank(axis=1, method="first", ascending=False) == 1
            ok[t] = ok[t] & best
    return ok


def month_ends(dates) -> list[str]:
    d = pd.Series(sorted(dates))
    return d.groupby(d.str[:7]).max().tolist()


def capped(weights: pd.Series, cap: float) -> pd.Series:
    """Scale to 1 with no weight above `cap`, the excess shared in proportion."""
    w = weights / weights.sum()
    if cap * len(w) <= 1:
        return pd.Series(1.0 / len(w), index=w.index)
    for _ in range(100):
        over = w > cap + 1e-12
        if not over.any():
            break
        fixed = w >= cap - 1e-12
        free = ~fixed
        w[fixed] = cap
        w[free] = w[free] / w[free].sum() * (1 - cap * fixed.sum())
    return w


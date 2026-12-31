"""Whose prices are these? The vendor files foreign shares, exchange test symbols and earlier companies under the symbols of US stocks. Used only to build the test data (scripts/build_testset.py)."""
from __future__ import annotations

import numpy as np
import pandas as pd

LIQUID, SHORT = 2e7, 6                         # dollars a day at which a US stock trades every session; a gap this short is a holiday or a missing row, a longer one can be a halt
MISSED, SHARE = 4, 0.25                        # foreign: at least this many missed sessions, in a quarter of its years
REUSED, BEFORE = 120, 10                       # a symbol silent for this many sessions came back as another company, if the first one was ever traded in size
HALTED = {"NBIS": "Yandex, halted from February 2022 to October 2024, now Nebius"}      # long silences that were real halts of one company
FOREIGN = {"BOOZT~", "KAHOT~", "MPAC_old~"}    # Nordic shares with too short a record for the rule, and Mpac of London
NOT_FOREIGN = {"BPL~"}                         # Buckeye Partners: holes only in 1998 to 2001
TEST = {"NTEST", "ZAZZT", "ZBZZT", "ZCZZT", "ZJZZT", "ZVZZT", "ZWZZT", "ZXYZ-A", "ZXZZT", "ZTEST", "ZTST", "IGZ", "CBO", "CBX", "ATEST", "MTEST", "PTEST"}      # the exchanges' own test symbols
NEW_COMPANY = {"NAPA_old~": "2021-03-18"}     # Duckhorn's first day; the small company before it shares the record without a pause
EARLIER = "_old9~"                             # the end of the name given to the first company of a reused symbol


def _gaps(d: pd.DataFrame, sessions: list[str]) -> pd.DataFrame:
    """d with, for each row that traded: i (session number), gap (sessions missed since the last one), liquid (usual dollars before it over LIQUID)."""
    x = d.loc[d["volume"] > 0, ["ticker", "date", "close", "volume"]].copy()
    x["i"] = pd.Index(sessions).get_indexer(x["date"])
    x = x[x["i"] >= 0]
    g = x.groupby("ticker", sort=False)
    x["gap"] = (x["i"] - g["i"].shift(1) - 1).fillna(0).astype(int)
    dollars = x["close"] * x["volume"]
    x["liquid"] = dollars.groupby(x["ticker"], sort=False).transform(lambda v: v.shift(1).rolling(20, min_periods=10).median()) > LIQUID
    return x


def reused(d: pd.DataFrame, sessions: list[str]) -> dict[str, str]:
    """{symbol: first day of the company that has it now}, where an earlier company had it. d: ticker, date, close, volume, sorted."""
    x = _gaps(d, sessions)
    big = (x["close"] * x["volume"] > LIQUID).groupby(x["ticker"], sort=False).cumsum()
    back = x[(x["gap"] >= REUSED) & (big >= BEFORE) & ~x["ticker"].isin(HALTED)]
    return back.groupby("ticker")["date"].max().to_dict()


def foreign(d: pd.DataFrame, sessions: list[str]) -> tuple[set[str], dict[str, str]]:
    """(symbols that are not US stocks, {dead symbol: day from which the record is leftovers}). A US stock trading $20M a day practically never misses a session; a foreign one misses its own holidays each
    year. When only the last year of a dead company has holes, the company had gone and only stray prints followed. d: ticker, date, close, volume, sorted."""
    x = _gaps(d, sessions)
    x["year"], x["missed"] = x["date"].str[:4], x["liquid"] & x["gap"].between(1, SHORT)
    y = x.groupby(["ticker", "year"]).agg(missed=("missed", "sum"), days=("liquid", "sum")).reset_index()
    y = y[y["days"] >= 20]
    y["bad"] = y["missed"] >= 2
    t = y.groupby("ticker").agg(missed=("missed", "sum"), bad=("bad", "sum"), years=("bad", "size"), last=("year", "max"))
    out = set(t.index[(t["missed"] >= MISSED) & (t["bad"] >= SHARE * t["years"]) & ((t["bad"] >= 2) | (t["years"] == 1))]) | (FOREIGN & set(d["ticker"].unique()))
    out -= NOT_FOREIGN
    long = x[(x["gap"] >= REUSED / 2) & x["liquid"] & x["ticker"].str.endswith("~") & ~x["ticker"].str.endswith(EARLIER) & ~x["ticker"].isin(out)]
    ends = long.groupby("ticker")["date"].min().to_dict()          # silent for months after trading in size: whatever follows is not that company
    for k in y[y["bad"] & y["ticker"].str.endswith("~") & ~y["ticker"].isin(out)].itertuples():
        if k.year == t.loc[k.ticker, "last"]:
            day = x.loc[(x["ticker"] == k.ticker) & (x["year"] == k.year) & x["missed"], "date"].min()
            ends[k.ticker] = min(day, ends.get(k.ticker, day))
    return out, ends


def renamed(d: pd.DataFrame, least: int = 15, share: float = 0.9) -> dict[str, str]:
    """{symbol whose record stops: the symbol under which the same company goes on}: MSGS became MSGK, and both records hold the whole history. Found by equal daily moves, because the vendor may restate
    one of the two for a split. d: ticker, date, close, volume of the last year or more, sorted."""
    x = d[d["volume"] > 0]
    last = x.groupby("ticker")["date"].max()
    x = x.assign(move=x.groupby("ticker", sort=False)["close"].pct_change())
    x = x[x["move"].abs().between(0.002, 1)]
    x["k"] = (x["move"] * 1e4).round().astype(int)
    stops = x[x["ticker"].map(last) < last.max()].groupby("ticker").tail(60)
    m = stops[["ticker", "date", "k"]].merge(x[["ticker", "date", "k"]], on=["date", "k"], suffixes=("", "_b"))
    m = m[(m["ticker"] != m["ticker_b"]) & (m["ticker_b"].map(last).to_numpy() > m["ticker"].map(last).to_numpy())]
    n, seen, out = m.groupby(["ticker", "ticker_b"]).size().sort_values(ascending=False), stops.groupby("ticker").size(), {}
    for (a, b), k in n.items():
        if k >= least and k >= share * seen[a] and a not in out:
            out[a] = b
    return {a: out.get(b, b) for a, b in out.items()}


def copies(d: pd.DataFrame, least: int = 15, share: float = 0.9) -> dict[str, str]:
    """{dead record to leave out: the longer one that holds the same days}: C3.ai was filed as AI and, up to February 2021, as AI_old1. Found by equal daily moves over the first 60 days that moved.
    d: ticker, date, close, volume, sorted."""
    x = d.loc[d["volume"] > 0, ["ticker", "date", "close"]]
    move = x["close"] / x.groupby("ticker", sort=False)["close"].shift(1) - 1
    x = x.assign(k=(move * 1e4).round())[move.abs().between(0.002, 1)]
    head = x[x["ticker"].str.endswith("~")].groupby("ticker", sort=False).head(60)
    keys = pd.MultiIndex.from_frame(head[["date", "k"]]).unique()
    y = x[x["date"].isin(set(head["date"]))]
    y = y[pd.MultiIndex.from_frame(y[["date", "k"]]).isin(keys)]
    m = head[["ticker", "date", "k"]].merge(y[["ticker", "date", "k"]], on=["date", "k"], suffixes=("", "_b"))
    n, seen, rows, out = m[m["ticker"] != m["ticker_b"]].groupby(["ticker", "ticker_b"]).size(), head.groupby("ticker").size(), d.groupby("ticker").size(), {}
    for (a, b), k in n.sort_values(ascending=False, kind="stable").items():
        if k >= least and k >= share * seen[a] and (rows[a], a) < (rows[b], b) and a not in out and b not in out:
            out[a] = b
    return out


def joined(d: pd.DataFrame, copy: dict[str, str], sessions: list[str], least: int = 20) -> tuple[pd.DataFrame, dict[str, str], dict[str, str]]:
    """d without the copies, but with the days only a copy has: Evine Live became iMedia, and the longer record stops in 2019 while the other goes on to 2023. The later days are put on the scale of the
    record they are added to. Returns (d, {kept record: the symbol it ended under}, {kept record: first day}, for a kept record whose earlier part, before a pause of `least` sessions, was another company).
    d: ticker, date, open, high, low, close, adjusted_close, volume, sorted; dead companies only."""
    def top(t):
        while t in copy:
            t = copy[t]
        return t
    rows = {t: x for t, x in d[d["ticker"].isin(set(copy) | {top(t) for t in copy})].groupby("ticker", sort=False)}
    at, alias, start, new = {s: i for i, s in enumerate(sessions)}, {}, {}, {}
    for a in sorted((t for t in copy if t in rows), key=lambda t: rows[t]["date"].iloc[-1]):
        t = top(a)
        if t not in rows:                                          # the company is alive: its own record is complete
            continue
        x, y = rows[a], new.get(t, rows[t])
        tail, both = x[x["date"] > y["date"].iloc[-1]], x.merge(y, on="date", suffixes=("", "_b"))
        if len(tail) < least or both.empty:
            continue
        z = both.iloc[-1]
        k, m = z["close_b"] / z["close"], z["adjusted_close_b"] / z["adjusted_close"]
        tail = tail.assign(ticker=t, volume=tail["volume"] / k, adjusted_close=tail["adjusted_close"] * m, **{c: tail[c] * k for c in ("open", "high", "low", "close")})
        before = y[y["date"] < x["date"].iloc[0]]
        own = NEW_COMPANY.get(t)
        if own:
            y, start[t] = y[y["date"] >= own], own
        elif len(before) and at.get(x["date"].iloc[0], 0) - at.get(before["date"].iloc[-1], 0) > least:
            y = y[y["date"] >= x["date"].iloc[0]]
            start[t] = x["date"].iloc[0]
        new[t], alias[t] = pd.concat([y, tail]), a
    out = d[~d["ticker"].isin(set(copy) | set(new))]
    return pd.concat([out, *new.values()]).sort_values(["ticker", "date"], kind="stable").reset_index(drop=True), alias, start


def wrong_opens(d: pd.DataFrame) -> pd.Series:
    """True where the open is, three times or more in this record, 30% or more away from the close before while the day closes where it was: a wrong first price, as Web.com at $7.58 between $34.85 and $36.61. d: ticker, open, close, sorted by date."""
    prev = d.groupby("ticker", sort=False)["close"].shift(1)
    with np.errstate(all="ignore"):
        odd = (np.log(d["open"] / prev).abs() > 0.35) & (np.log(d["close"] / prev).abs() < 0.10) & (d["close"] >= 5) & (d["close"] * d["volume"] > LIQUID / 4)
    return odd & (odd.groupby(d["ticker"], sort=False).transform("sum") >= 3)              # once is a wild morning (Regions Financial in March 2023), again and again is a bad feed


def doubles(d: pd.DataFrame) -> dict[str, str]:
    """{dead symbol to leave out: the symbol kept}: one company filed twice, as Farfetch under FTCH and, after the delisting, FTCHF. The longer record stays. d: ticker, date, close, volume, sorted."""
    look = d[(d["volume"] > 0) & (d["close"] >= 1)].groupby("ticker").tail(250)
    k = look[["ticker", "date"]].assign(cents=(look["close"] * 100).round().astype("int64"))
    m = k.merge(k, on=["date", "cents"], suffixes=("", "_b"))
    m = m[m["ticker"] != m["ticker_b"]].groupby(["ticker", "ticker_b"]).size()
    rows, seen, out = d.groupby("ticker").size(), k.groupby("ticker").size(), {}
    for (a, b), n in m.items():                                    # the same price to the cent on nearly every day: chance does that to no pair, not even blank-check companies at $10
        if n >= 20 and n >= 0.8 * min(seen[a], seen[b]) and (rows[a], a) < (rows[b], b) and b not in out:
            out[a] = b
    return out

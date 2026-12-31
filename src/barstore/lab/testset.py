"""The data the tests run on: the live store plus the companies that no longer trade, and dates on which facts were really public.
A dead company's symbol gets "~" at the end, because symbols are used again (GM, BSC). Nothing here writes to the live store."""
from __future__ import annotations

import numpy as np
import pandas as pd

SOONEST, USUAL_LAG = 15, 60                    # days after the quarter: a filing dated sooner is not believed and counts as public after the usual lag (as in rk.bands)
FIRST_REPORT = 5                               # days: earnings dated sooner after the period's end are placeholders
MOVE = 0.0005                                  # change of the adjustment that counts as a dividend or split, not rounding
DEAD = "~"
FAILED, AFTER = 0.5, 0.70                      # a company whose last price is under half its best close of six months failed; its holders then lost a further 30% (Shumway 1997)


def public_day(quarter: pd.Series, filed: pd.Series) -> pd.Series:
    """The first day a statement can have been known, as YYYY-MM-DD."""
    end, f = pd.to_datetime(quarter), pd.to_datetime(filed, errors="coerce")
    return f.where((f - end).dt.days >= SOONEST, end + pd.Timedelta(days=USUAL_LAG)).dt.strftime("%Y-%m-%d")


def believable_reports(e: pd.DataFrame) -> pd.Series:
    """False for earnings dated before anyone could have added them up."""
    gap = (pd.to_datetime(e["report_date"], errors="coerce") - pd.to_datetime(e["period_end"], errors="coerce")).dt.days
    return ~(gap < FIRST_REPORT)


def dead_actions(d: pd.DataFrame) -> pd.DataFrame:
    """Splits and dividends of dead companies, read from the vendor's adjusted close. Each is stored as one price factor (type "split"), which back-adjusts exactly and leaves traded prices alone.
    d: ticker, date, close, adjusted_close, sorted."""
    r = d["adjusted_close"] / d["close"]
    step = r.groupby(d["ticker"]).shift(1) / r             # under 1 at a dividend or a split into more shares
    # the adjusted close has 4 decimals, so a cheap adjusted price moves the ratio by rounding alone
    noise = 1.5e-4 / d["adjusted_close"].abs().clip(lower=1e-9)
    real = np.isfinite(step) & (step > 0) & ((step - 1).abs() > np.maximum(MOVE, noise))
    x = d.loc[real, ["ticker", "date"]].rename(columns={"date": "ex_date"})
    return x.assign(type="split", value=(1 / step[real]).to_numpy())


def clean_dead(d: pd.DataFrame, listed: pd.DataFrame, live: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Rows fit to use, and the symbols left out because a living company's bars hold the same history (a renamed or double-listed stock would otherwise count twice).
    live: ticker, date, close for the living."""
    d = d.dropna(subset=["date", "close", "adjusted_close"])
    p = d[["open", "high", "low", "close", "adjusted_close"]]
    d = d[(p > 0).all(axis=1) & (p < 999_999).all(axis=1) & (d["high"] >= d["low"])]
    d = d.sort_values(["ticker", "date"]).drop_duplicates(["ticker", "date"])
    look = d[(d["volume"] > 0) & (d["close"] >= 5)].groupby("ticker").tail(60)
    cents = lambda x: (x["close"] * 100).round().astype("int64")
    here = look[["ticker", "date"]].assign(cents=cents(look))
    there = live[live["date"].isin(set(here["date"]))]
    same = here.merge(there[["ticker", "date"]].assign(cents=cents(there)), on=["date", "cents"], suffixes=("", "_live"))
    n, days = same.groupby(["ticker", "ticker_live"]).size(), look.groupby("ticker").size()
    twins = sorted({t for (t, _), k in n.items() if k >= 20 and k >= 0.8 * days[t]})
    return d[~d["ticker"].isin(twins)], twins


def last_payment(d: pd.DataFrame, sessions: list[str]) -> pd.DataFrame:
    """One more bar for each company that failed: the session after its last price, at 70% of it. Companies that were bought keep their last price, which is close to what was paid."""
    top = d.groupby("ticker")["close"].transform(lambda x: x.rolling(126, min_periods=1).max())
    z = d.assign(top=top).groupby("ticker").tail(1)
    z = z[z["close"] < FAILED * z["top"]].drop(columns="top")
    days = np.array(sessions, object)
    at = np.searchsorted(days, z["date"].to_numpy(object), side="right")
    z, at = z[at < len(days)], at[at < len(days)]
    z = z.assign(date=days[at])
    for k in ("open", "high", "low", "close", "adjusted_close"):
        z[k] = z[k] * AFTER
    return pd.concat([d, z]).sort_values(["ticker", "date"], kind="stable")


UP, DOWN, BACK, SESSIONS = 2.5, 0.2, 1.4, 10     # a day's jump or fall that needs explaining; how near the old price counts as back; within how many sessions


def two_companies(d: pd.DataFrame) -> tuple[list[str], dict[str, str]]:
    """Symbols whose record mixes two companies' prices or two share counts. (to leave out: the price jumps and is back within two weeks;
    to start later: it jumps once and stays, so what came before is another record. {symbol: first believable day}).
    A real crash is kept: it ends under $5 or stays under the old price without a return. d: ticker, date, close, adjusted_close, sorted."""
    out, start = [], {}
    c = d["adjusted_close"].to_numpy(float)
    move = c / d.groupby("ticker")["adjusted_close"].shift(1).to_numpy(float)
    odd = (move >= UP) | (move <= DOWN)
    where = d.groupby("ticker").indices
    for t in d.loc[odd, "ticker"].unique():
        i = where[t]
        p, raw, k = c[i], d["close"].to_numpy(float)[i], np.flatnonzero(odd[i])
        k = k[(raw[k] >= 1) | (raw[k - 1] >= 1)]                       # pennies do this for real
        for x in k:
            later = p[x + 1: x + 1 + SESSIONS] / p[x - 1]
            if ((later > 1 / BACK) & (later < BACK)).any():
                out.append(t)
                break
            if p[x] > p[x - 1] or raw[x] >= 5:
                start[t] = str(d["date"].iloc[i[x]])
    return out, {t: s for t, s in start.items() if t not in out}

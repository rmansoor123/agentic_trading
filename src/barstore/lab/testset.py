"""The data the tests run on: the live store plus the companies that no longer trade, and dates on which facts were really public.
A dead company's symbol gets "~" at the end, because symbols are used again (GM, BSC). Nothing here writes to the live store."""
from __future__ import annotations

import numpy as np
import pandas as pd

SOONEST, USUAL_LAG, YEAR_LAG = 15, 60, 90             # days after the quarter: a filing dated sooner is not believed and counts as public after the usual lag (as in rk.bands)
FIRST_REPORT = 5                               # days: earnings dated sooner after the period's end are placeholders
MOVE = 0.0005                                  # change of the adjustment that counts as a dividend or split, not rounding
DEAD = "~"
CHEAP, CRASHED = 5.0, 0.40                        # and it ended under $5, or fell 40% in its last two days (SVB). Others were bought or renamed after a weak half-year (Kodiak Oil, WW)
FAILED, AFTER = 0.5, 0.70                      # a company whose last price is under half its best close of six months failed; its holders then lost a further 30% (Shumway 1997)


def estimated(quarter: pd.Series, filed: pd.Series) -> pd.Series:
    """True where the filing date cannot be real, so the public day is an estimate."""
    return ~((pd.to_datetime(filed, errors="coerce") - pd.to_datetime(quarter)).dt.days >= SOONEST)


def public_day(quarter: pd.Series, filed: pd.Series, reported: pd.Series | None = None) -> pd.Series:
    """The first day a statement can have been known, as YYYY-MM-DD: the filing day, or an estimate where that is not believable (60 days after the quarter, 90 after December,
    when the slower yearly report is due). Never before the day the company reported its earnings, if that is known."""
    end, f = pd.to_datetime(quarter), pd.to_datetime(filed, errors="coerce")
    day = f.where(~estimated(quarter, filed), end + pd.to_timedelta(np.where(end.dt.month.eq(12), YEAR_LAG, USUAL_LAG), unit="D"))
    if reported is not None:
        r = pd.to_datetime(reported, errors="coerce")
        day = day.where(~((r > day) & ((r - end).dt.days <= 200)), r)
    return day.dt.strftime("%Y-%m-%d")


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


def last_payment(d: pd.DataFrame, sessions: list[str], after: float = AFTER) -> pd.DataFrame:
    """One more bar for each company that failed: the session after its last price, at 70% of it. Companies that were bought keep their last price, which is close to what was paid."""
    top = d.groupby("ticker")["adjusted_close"].transform(lambda x: x.rolling(126, min_periods=1).max())      # adjusted, or a split or payment would look like a failure
    crashed = d["adjusted_close"] < (1 - CRASHED) * d.groupby("ticker")["adjusted_close"].shift(1)
    z = d.assign(top=top, crashed=crashed | crashed.groupby(d["ticker"]).shift(1, fill_value=False)).groupby("ticker").tail(1)
    z = z[(z["adjusted_close"] < FAILED * z["top"]) & ((z["close"] < CHEAP) | z["crashed"])].drop(columns=["top", "crashed"])
    days = np.array(sessions, object)
    at = np.searchsorted(days, z["date"].to_numpy(object), side="right")
    z, at = z[at < len(days)], at[at < len(days)]
    z = z.assign(date=days[at])
    for k in ("open", "high", "low", "close", "adjusted_close"):
        z[k] = z[k] * after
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


FELL, CALM, ORDINARY, GONE_QUIET = 0.62, 0.035, 1.5, 0.1      # a day's fall that needs explaining; daily swings of a calm stock; dollar volume against the usual that no real crash has; trading that has all but stopped
PAID_OUT = {("AABA~", "2019-09-24"): "liquidation payment", ("ACTA~", "2018-02-02"): "liquidation payment", ("EQC~", "2024-12-09"): "liquidation payment", ("MIC_old~", "2021-10-08"): "payment after a sale",
            ("UTX~", "2020-04-03"): "Carrier and Otis given to holders", ("ARNC~", "2020-04-01"): "company split in two"}      # holders were paid, but the vendor's record shows only the lower price


def false_crashes(d: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Falls in dead companies' records that no holder suffered. (repaired rows, what was done).
    ended: the price collapses while trading all but stops, so the company was already gone and these are leftover prints; the record ends the day before.
    neutral: a calm stock falls 38% or more on ordinary trading while the market holds up (a crash trades many times the usual), or the payment is known; a split, spin-off or payment is missing, and that day counts as no change.
    d: ticker, date, close, adjusted_close, volume, sorted."""
    d = d.reset_index(drop=True)
    g = d.groupby("ticker", sort=False)
    prev, n = g["adjusted_close"].shift(1), g.cumcount()
    m = d["adjusted_close"] / prev
    dollars = d["close"] * d["volume"]
    usual = dollars.shift(1).rolling(20).median().where(n > 20)
    swing = np.log(m.where(m > 0)).shift(1).rolling(20).std().where(n > 21)
    moving = (m != 1).shift(1).rolling(20).sum() >= 15                         # not halted or stale before
    x = dollars / usual
    fell = (m < FELL) & moving & (g["close"].shift(1) >= 3)
    size = g["close"].transform("size")
    later = pd.Series({i: dollars.iloc[i: i + min(20, size.iloc[i] - n.iloc[i])].median() for i in np.flatnonzero(fell & (x < GONE_QUIET))}, dtype=float).reindex(d.index)
    ended = fell & (later < GONE_QUIET * usual)
    known = pd.Series([k in PAID_OUT for k in zip(d["ticker"], d["date"])], index=d.index) & prev.notna()
    whole_market = m.groupby(d["date"]).transform("median")                    # on a day like 9 March 2020 a fall needs no other reason
    neutral = known | (fell & ~ended & (x < ORDINARY) & (swing < CALM) & (whole_market > 0.97))
    end = d[ended].groupby("ticker")["date"].min()
    log = d[["ticker", "date", "close"]].assign(before=g["close"].shift(1), did=np.where(ended, "ended", "neutral"), usual=usual)[ended | neutral]
    factor = m.where(neutral, 1.0)
    whole = factor.groupby(d["ticker"], sort=False).transform("prod")
    d = d.assign(adjusted_close=d["adjusted_close"] * whole / factor.groupby(d["ticker"], sort=False).cumprod())      # earlier prices are lowered, as for a split
    return d[~(d["date"] >= d["ticker"].map(end).fillna("9999"))].reset_index(drop=True), log.reset_index(drop=True)


NEAR = 10                                                      # sessions around the recorded day in which a split's price move is looked for


def repair_splits(actions: pd.DataFrame, bars: pd.DataFrame, funds: set[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Splits of living stocks set right against their own prices. (actions, what was done).
    moved: the price changed by the ratio on another day close by, so the split gets that day. dropped: the price never moved, so past prices are adjusted already.
    twice: past prices carry the ratio one time too many (only for funds, which cannot crash like that). left: none of these; a real crash and a split can fall together.
    actions: ticker, ex_date, type, value. bars: ticker, date, open, close, sorted."""
    s = actions[actions["type"].eq("split")]
    s = s[np.log(s["value"].astype(float)).abs() > np.log(1.2)]
    D, O, C = bars["date"].to_numpy(str), bars["open"].to_numpy(float), bars["close"].to_numpy(float)
    where = bars.groupby("ticker").indices
    log, drop, extra, day = [], [], [], {}
    for x in s.itertuples():
        i = where.get(x.ticker)
        if i is None:
            continue
        d, k, v = D[i], int(np.searchsorted(D[i], str(x.ex_date)[:10])), float(np.log(float(x.value)))
        if not 0 < k < len(i):
            continue
        near = np.arange(max(1, k - NEAR), min(len(i), k + NEAR + 1))
        with np.errstate(divide="ignore", invalid="ignore"):
            a, b = np.log(C[i][near] / C[i][near - 1]), np.log(O[i][near] / C[i][near - 1])
        off = np.fmin(abs(a + v), abs(b + v)) / abs(v)
        at = k - near[0]
        if not off[at] > 0.5:
            continue
        best = int(np.nanargmin(off))
        if off[best] < 0.25:
            did, day[x.Index] = "moved", d[near[best]]
        elif abs(a[at]) < 0.3 * abs(v):
            did = "dropped"
            drop.append(x.Index)
        elif x.ticker in funds and abs(a[at] + 2 * v) < 0.25 * abs(v):
            did = "twice"
            extra.append(x.Index)
        else:
            did = "left"
        log.append((x.ticker, str(x.ex_date)[:10], float(x.value), did, day.get(x.Index)))
    out = actions.copy()
    out.loc[list(day), "ex_date"] = list(day.values())
    out = pd.concat([out.drop(index=drop), actions.loc[extra]], ignore_index=True)
    return out, pd.DataFrame(log, columns=["ticker", "ex_date", "value", "did", "to"])


def lend(x: pd.DataFrame, dead: pd.DataFrame, living: pd.DataFrame, day: str = "available_from") -> pd.DataFrame:
    """Rows of a table that names companies by the symbol they had then, given to the dead company that had the symbol on that day. Rows from a time when a living company traded under it stay.
    dead: ticker, first_date, last_date. living: ticker, first_date."""
    base = dead["ticker"].str[:-1].str.replace(r"_old\d*$", "", regex=True)
    d = dead.assign(base=base).sort_values("last_date").drop_duplicates("ticker")
    m = x[["ticker", day]].assign(row=np.arange(len(x))).merge(d[["base", "ticker", "first_date", "last_date"]].rename(columns={"ticker": "to"}), left_on="ticker", right_on="base")
    on = m[day].astype(str).str[:10]
    since = m["ticker"].map(living.drop_duplicates("ticker").set_index("ticker")["first_date"].astype(str).str[:10]).fillna("9999")
    m = m[(on >= m["first_date"]) & (on <= m["last_date"]) & (on < since)].drop_duplicates("row")
    out = x.reset_index(drop=True).copy()
    names = out["ticker"].to_numpy(object).copy()
    names[m["row"].to_numpy()] = m["to"].to_numpy(object)
    return out.assign(ticker=names)

"""Industries against SPY, QQQ and IWM: correlation and beta of daily returns, now and against their own past.
Tests: scripts/run_industry_correlation_study.py, spec docs/superpowers/specs/2026-12-25-industry-correlation-design.md."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.macro.industry import MIN_MEMBERS

INDEXES = {"SPY": "S&P 500", "QQQ": "Nasdaq 100", "IWM": "Small caps"}
NOW, PAST, HISTORY = 63, 252, 756
CYCLICAL = ("Technology", "Consumer Cyclical", "Industrials")
DEFENSIVE = ("Utilities", "Consumer Defensive", "Healthcare")


def levels(ind: pd.DataFrame, level: str = "industry") -> pd.DataFrame:
    x = ind[ind["level"] == level]
    p, n = (x.pivot(index="date", columns="group", values=k) for k in ("index_ew", "n"))
    p.index = n.index = p.index.astype(str)
    return p.where(n >= MIN_MEMBERS)


def against(r: pd.DataFrame, m: pd.Series, n: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Rolling correlation and beta of every column of `r` to `m`, over n sessions, all n present."""
    m = m.reindex(r.index)
    a = r.where(m.notna(), axis=0)
    b = pd.DataFrame(np.where(a.notna(), m.to_numpy()[:, None], np.nan), index=r.index, columns=r.columns)
    ma, mb = a.rolling(n).mean(), b.rolling(n).mean()
    cov = (a * b).rolling(n).mean() - ma * mb
    va, vb = (a * a).rolling(n).mean() - ma ** 2, (b * b).rolling(n).mean() - mb ** 2
    return (cov / np.sqrt(va * vb)).clip(-1, 1), cov / vb


def percentile(s: pd.Series, n: int = HISTORY) -> pd.Series:
    """Where each value stands among its own last n, 0 to 1."""
    return s.rolling(n, min_periods=n // 2).rank(pct=True)


WEEK, YEARS, BREAK = 5, 3, 0.10


def snapshot(ind: pd.DataFrame, px: pd.DataFrame, parents: dict[str, str | None]) -> dict:
    """What the page shows. ind: data/macro/industries.parquet (four years or more); px: closes of INDEXES by date;
    parents: industry -> sector. `own` is the 63-session return the S&P 500 does not explain (return less beta x its return)."""
    def f(v):
        return float(v) if pd.notna(v) and np.isfinite(v) else None
    out: dict = {}
    for level in ("sector", "industry"):
        lv = levels(ind, level)
        lv = lv.loc[:, lv.iloc[-1].notna()]
        p = px.reindex(lv.index)
        if p.iloc[-1].isna().any():
            raise RuntimeError(f"index prices do not reach {lv.index[-1]}")
        r, m = lv.pct_change(fill_method=None), p.pct_change(fill_method=None)
        now = {t: against(r, m[t], NOW) for t in INDEXES}
        spy = now["SPY"][0]
        past = against(r, m["SPY"], PAST)[0].shift(NOW).iloc[-1]
        ret = lv.iloc[-1] / lv.iloc[-1 - NOW] - 1
        own = ret - now["SPY"][1].iloc[-1] * float(p["SPY"].iloc[-1] / p["SPY"].iloc[-1 - NOW] - 1)
        rows = [{"name": g, "sector": parents.get(g) if level == "industry" else None, "corr": {t: f(now[t][0][g].iloc[-1]) for t in INDEXES},
                 "beta": {t: f(now[t][1][g].iloc[-1]) for t in INDEXES}, "past": f(past[g]), "change": f(spy[g].iloc[-1] - past[g]), "ret": f(ret[g]), "own": f(own[g])}
                for g in lv if f(spy[g].iloc[-1]) is not None]
        out["industries" if level == "industry" else "sectors"] = sorted(rows, key=lambda x: -x["corr"]["SPY"])
        if level == "industry":
            avg = spy.mean(axis=1).dropna()
            recent = avg.tail(252 * YEARS)
            out["together"] = {"now": float(avg.iloc[-1]), "percentile": f(percentile(avg).iloc[-1]), "median": float(recent.median()),
                               "history": [{"date": d, "value": round(float(v), 4)} for d, v in recent.iloc[::-WEEK][::-1].items()]}
            out["broke_away"] = [x["name"] for x in sorted((x for x in rows if x["change"] is not None and x["change"] <= -BREAK), key=lambda x: x["change"])][:8]
            out["joined"] = [x["name"] for x in sorted((x for x in rows if x["change"] is not None and x["change"] >= BREAK), key=lambda x: -x["change"])][:8]
            out["date"] = lv.index[-1]
    return {**out, "indexes": INDEXES}


INTRADAY = {"1D": 1, "5D": 5, "10D": 10}             # sessions of 15-minute moves: a day has one daily move, which has no correlation
DAILY = {"1M": 21, "3M": 63, "6M": 126, "1Y": 252}
PERIODS = {**INTRADAY, **DAILY}
MIN_BARS, SHIFT, STEP = 10, 0.30, 10


def quarter_hours(closes: dict[str, pd.Series]) -> pd.DataFrame:
    """15-minute closes from finer ones; a fund that did not trade in a quarter keeps its last price of that day."""
    if not closes:
        return pd.DataFrame()
    x = pd.DataFrame({t: s[~s.index.duplicated(keep="last")].resample("15min").last() for t, s in closes.items()})
    x = x.dropna(how="all")
    return x.groupby(x.index.date).ffill()


def timeline(close: pd.DataFrame, minutes: pd.DataFrame, industries: pd.DataFrame) -> list[dict]:
    """Each fund's correlation with the three indexes from one day to one year, its line over three years, and what it holds for."""
    from barstore.macro.etfs import ALL, BY_INDUSTRY, WEAK_FIT

    def f(v, n=4):
        return round(float(v), n) if pd.notna(v) and np.isfinite(v) else None
    r = close.pct_change(fill_method=None)
    short = minutes.groupby(minutes.index.date).pct_change(fill_method=None) if len(minutes) else pd.DataFrame()
    dates = sorted(set(short.index.date)) if len(short) else []
    by = {p: short[pd.Index(short.index.date) >= dates[-n]] for p, n in INTRADAY.items() if len(dates) >= n}
    ind = industries.pct_change(fill_method=None).reindex(r.index).tail(PAST)
    beta = against(r, r["SPY"], PAST)[1].iloc[-1]
    lines = {t: against(r, r[t], NOW)[0].tail(252 * YEARS).iloc[::-STEP][::-1] for t in INDEXES}
    funds = {e: v for e, v in ALL.items() if e in close}
    near = r[list(funds)].tail(PAST).corr(min_periods=PAST - 5)
    out = []
    for e, (name, sector, _) in funds.items():
        if pd.isna(close[e].iloc[-1]):
            continue
        corr = {}
        for t in INDEXES:
            c = {p: f(x[e].corr(x[t], min_periods=MIN_BARS), 2) if e in x and t in x else None for p, x in by.items()}
            corr[t] = {p: c.get(p) for p in INTRADAY} | {p: f(r[e].tail(n).corr(r[t].tail(n), min_periods=n), 2) for p, n in DAILY.items()}
        gone = {p: f(close[e].iloc[-1] / close[e].iloc[-1 - n] - 1) for p, n in {**INTRADAY, **DAILY}.items()}
        own = f(gone["1M"] - beta[e] * (close["SPY"].iloc[-1] / close["SPY"].iloc[-1 - DAILY["1M"]] - 1)) if gone["1M"] is not None else None
        a, b = corr["SPY"]["1M"], corr["SPY"]["1Y"]
        change = f(a - b, 2) if a is not None and b is not None else None
        held = [{"name": i, "fit": f(ind[i].corr(r[e].tail(PAST), min_periods=200), 2)} for i, t in BY_INDUSTRY.items() if t == e and i in ind and pd.notna(industries[i].iloc[-1])]
        peers = near[e].drop(e).dropna().sort_values(ascending=False).head(3)
        out.append({"ticker": e, "name": name, "sector": sector, "corr": corr, "moves": gone, "beta": f(beta[e], 2), "own": own, "change": change,
                    "state": None if change is None else "away" if change <= -SHIFT else "closer" if change >= SHIFT else "steady",
                    "industries": [{**h, "weak": h["fit"] is None or h["fit"] < WEAK_FIT} for h in held], "near": [{"ticker": t, "corr": f(v, 2)} for t, v in peers.items()],
                    "line": {t: [f(v, 2) for v in lines[t][e]] for t in INDEXES}, "dates": None})
    for x in out[:1]:                                # one set of dates for every line
        x["dates"] = list(lines["SPY"].index)
    return out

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

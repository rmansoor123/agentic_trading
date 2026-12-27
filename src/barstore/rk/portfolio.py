"""The RK indices as portfolios: a journal of what each held, its returns going on from the test, and the figures the page shows."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.rk import index as X
from barstore.rk.scorecard import annual, drawdown

LIVE_FROM = "2026-12-24"                          # the test ends here; every later day was unseen when the rules were set
KEYS = ["decided", "index", "kind"]


def journal_rows(decided: str, plans: dict[tuple[str, str], dict[str, float]]) -> pd.DataFrame:
    return pd.DataFrame([{"decided": decided, "index": i, "kind": k, "ticker": t, "weight": float(w)} for (i, k), ws in plans.items() for t, w in ws.items()])


def add(journal: pd.DataFrame | None, rows: pd.DataFrame) -> pd.DataFrame:
    """A month already in the journal is never rewritten."""
    if journal is None or journal.empty:
        return rows
    if rows["decided"].min() <= journal["decided"].max():
        raise ValueError(f"{rows['decided'].min()} is not after {journal['decided'].max()}")
    return pd.concat([journal, rows], ignore_index=True)


def due(days: list[str], decided: str) -> str | None:
    """The last session of the latest finished month, if it has not been decided yet."""
    ends = pd.Series(days).groupby(pd.Series(days).str[:7]).max().tolist()[:-1]
    return ends[-1] if ends and ends[-1] > decided else None


def go_on(history: pd.Series, journal: pd.DataFrame, ret: pd.DataFrame) -> pd.Series:
    """The tested daily returns, continued with the journal's holdings after the test's last day."""
    rows = {list(ret.index).index(d): g.set_index("ticker")["weight"] for d, g in journal.groupby("decided")}
    live = X.index_returns(ret, rows)
    return pd.concat([history.dropna(), live[live.index > history.dropna().index[-1]]])


def compound(r: pd.Series) -> float | None:
    r = r.dropna()
    return float((1 + r).prod() - 1) if len(r) else None


def figures(r: pd.Series, fund: pd.Series) -> dict:
    f = fund.reindex(r.index).fillna(0.0)
    y = r.index.str[:4]
    years = [{"year": int(k), "ret": compound(r[y == k]), "fund": compound(f[y == k])} for k in sorted(set(y))]
    full = [v for v in years if v["year"] < int(r.index[-1][:4])]

    def both(m):
        return {"ret": compound(r[m]), "fund": compound(f[m])}
    last = np.arange(len(r)) >= len(r) - 21
    return {"annual": annual(r), "fund_annual": annual(f), "years_ahead": sum(v["ret"] > v["fund"] for v in full), "years_counted": len(full), "fall": drawdown(r), "fund_fall": drawdown(f), "years": years,
            "ytd": both(y == y[-1]), "month": both(last), "live": both(r.index > LIVE_FROM)}


def curve(r: pd.Series) -> dict[str, float]:
    """Growth of $100 at each month's end."""
    v = 100 * (1 + r.fillna(0.0)).cumprod()
    return v.groupby(v.index.str[:7]).last().round(1).to_dict()


def holdings(weights: pd.Series, ret: pd.DataFrame, decided: str) -> pd.DataFrame:
    """Weights drifted with prices since they took effect, the close after the deciding one, and each stock's return since."""
    i = list(ret.index).index(decided)
    grown = (1 + ret.iloc[i + 2:][weights.index].fillna(0.0)).prod()
    now = weights * grown
    return pd.DataFrame({"weight": now / now.sum(), "since": grown - 1}).sort_values("weight", ascending=False)

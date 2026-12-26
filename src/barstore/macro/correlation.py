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

"""Relative value: two things that normally move together and now do not.
Tests: scripts/run_correlation_strategy_study.py, spec docs/superpowers/specs/2026-12-25-correlation-strategies-design.md."""
from __future__ import annotations

import numpy as np
import pandas as pd

YEAR, WINDOW, MIN_CORR, MAX_CORR, OPEN_Z = 252, 60, 0.80, 0.98, 2.0
ENTER_S, MAX_DAYS, AWAY = 1.25, 30.0, 0.30


def stretch(a: pd.Series, b: pd.Series) -> tuple[pd.Series, pd.Series]:
    """(z, correlation) by date. z: how far log a less beta x log b is from its 60-session mean, in standard deviations;
    beta and correlation from the last 252 daily returns. Positive = a is the rich one."""
    x, y = a.pct_change(fill_method=None), b.pct_change(fill_method=None)
    cor = x.rolling(YEAR).corr(y)
    beta = x.rolling(YEAR).cov(y) / y.rolling(YEAR).var()
    la, lb = np.log(a), np.log(b)
    # the spread with today's beta over the whole window, so a changing beta never looks like a move
    ma, mb = la.rolling(WINDOW).mean(), lb.rolling(WINDOW).mean()
    va, vb, cab = la.rolling(WINDOW).var(), lb.rolling(WINDOW).var(), la.rolling(WINDOW).cov(lb)
    sd = np.sqrt((va + beta ** 2 * vb - 2 * beta * cab).clip(lower=0))
    return ((la - beta * lb) - (ma - beta * mb)) / sd.where(sd > 0), cor


def s_scores(r: pd.DataFrame, f: pd.DataFrame) -> pd.DataFrame:
    """Avellaneda and Lee's s-score of each stock against its own fund: `r` and `f` daily returns, same shape. Negative = cheap.
    NaN where returns are missing or the gap closes too slowly (more than MAX_DAYS sessions)."""
    R, F = r.to_numpy(dtype="float64"), f.to_numpy(dtype="float64")
    n = WINDOW
    out = np.full(R.shape, np.nan)
    for i in range(n - 1, len(R)):
        y, x = R[i - n + 1:i + 1], F[i - n + 1:i + 1]
        good = np.isfinite(y).all(axis=0) & np.isfinite(x).all(axis=0)
        if not good.any():
            continue
        y, x = y[:, good], x[:, good]
        xm, ym = x - x.mean(axis=0), y - y.mean(axis=0)
        beta = (xm * ym).sum(axis=0) / (xm ** 2).sum(axis=0)
        X = np.cumsum(ym - beta * xm, axis=0)
        p, q = X[:-1], X[1:]
        pm, qm = p - p.mean(axis=0), q - q.mean(axis=0)
        with np.errstate(all="ignore"):
            b = (pm * qm).sum(axis=0) / (pm ** 2).sum(axis=0)
            a = q.mean(axis=0) - b * p.mean(axis=0)
            noise = (qm - b * pm).var(axis=0)
            s = (X[-1] - a / (1 - b)) / np.sqrt(noise / (1 - b ** 2))
            quick = (b > 0) & (b < np.exp(-1 / MAX_DAYS))
        row = np.full(R.shape[1], np.nan)
        row[good] = np.where(quick, s, np.nan)
        out[i] = row
    return pd.DataFrame(out, index=r.index, columns=r.columns)

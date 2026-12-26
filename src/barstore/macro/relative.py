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


SHOW, EACH, MIN_MONEY = 8, 2, 10e6


def stretched(close: pd.DataFrame, money: pd.Series) -> list[dict]:
    """Pairs of funds OPEN_Z or more apart today, widest first, no fund more than EACH times. `money`: dollars a day."""
    from barstore.macro.etfs import ETFS
    # alphabetical, as in the study: beta of A on B is not one over beta of B on A, so the order decides borderline pairs
    names = [t for t in sorted(close) if money.get(t, 0) >= MIN_MONEY and close[t].tail(YEAR + 1).notna().all()]
    c = close[names].tail(2 * YEAR)
    found = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            z, cor = stretch(c[a], c[b])
            if np.isfinite(z.iloc[-1]) and abs(z.iloc[-1]) >= OPEN_Z and MIN_CORR <= cor.iloc[-1] <= MAX_CORR:
                buy, short = (b, a) if z.iloc[-1] > 0 else (a, b)
                line = (z if z.iloc[-1] < 0 else -z).tail(126)      # drawn as the buy against the short: low = cheap
                found.append({"buy": buy, "short": short, "z": float(abs(z.iloc[-1])), "corr": float(cor.iloc[-1]), "line": [round(float(v), 2) if np.isfinite(v) else None for v in line],
                              "buy_month": float(c[buy].iloc[-1] / c[buy].iloc[-22] - 1), "short_month": float(c[short].iloc[-1] / c[short].iloc[-22] - 1), "buy_name": ETFS[buy][0], "short_name": ETFS[short][0]})
    used: dict[str, int] = {}
    out = []
    for p in sorted(found, key=lambda p: -p["z"]):
        if max(used.get(p["buy"], 0), used.get(p["short"], 0)) < EACH and len(out) < SHOW:
            out.append(p)
            for t in (p["buy"], p["short"]):
                used[t] = used.get(t, 0) + 1
    return out

"""Where the result of an account came from. Every day's gain over equity is split without a remainder:
  market      what the S&P 500 fund's move explains: value x beta (known at the close before) x its move
  sector      the average stock of its sector beyond what the market explains of that
  stock       the rest of each stock's move; split into choice (as if all names of a side had the same size) and size (the sizes really held against that)
  hedge       the fund held against the book; short: everything the stocks sold short made
  trading     prices at which was bought and sold against the close of that day
  costs, borrowing
An average of sectors and betas is an estimate, so market and stock can take a little from each other; the sum is exact."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.book.account import Market

PARTS = ("market", "sector", "choice", "size", "short", "hedge", "trading", "costs", "borrowing")
WORDS = {"market": "Market, by its beta", "sector": "Sectors beyond the market", "choice": "Which stocks", "size": "Sizes of positions", "short": "Stocks sold short", "hedge": "S&P 500 hedge", "trading": "Prices paid against the close", "costs": "Trading costs", "borrowing": "Borrowing"}


def moves(M: Market) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(daily moves of stocks, of the fund, of each sector's average stock, its average beta) - what every account of this market is measured with."""
    c = M.close
    with np.errstate(all="ignore"):
        r = np.vstack([np.zeros(c.shape[1]), c[1:] / c[:-1] - 1])
    beta = np.clip(np.where(np.isfinite(M.beta), M.beta, 1.0), -1, 3)
    group = M.sector if M.group is None else M.group
    k, T = int(group.max()) + 1, len(c)
    sr, sb = np.zeros((T, k)), np.ones((T, k))
    known = np.isfinite(M.score)
    for s in range(1, T):
        on = known[s - 1] & np.isfinite(r[s, :-1]) & (np.abs(r[s, :-1]) < 1.5)
        n = np.bincount(group[on], minlength=k)
        ok = n >= 5
        sr[s, ok], sb[s, ok] = (np.bincount(group[on], r[s, :-1][on], minlength=k) / np.maximum(n, 1))[ok], (np.bincount(group[on], beta[s - 1][on], minlength=k) / np.maximum(n, 1))[ok]
        sr[s, ~ok] = r[s, -1]                                                       # too few stocks: the market stands in, and nothing is called a sector's doing
    return r, r[:, -1], sr, sb


def days(M: Market, d: pd.DataFrame, log: list, got=None) -> pd.DataFrame:
    """One row a session, PARTS as shares of the equity before it, and `all`, the account's return. d, log: account.run()."""
    r, spy, sr, sb = got or moves(M)
    group, S = M.sector if M.group is None else M.group, M.close.shape[1] - 1
    by: dict[int, list] = {}
    for z in log:
        by.setdefault(z[0], []).append(z)
    units, rows, was = np.zeros(S + 1), [], None
    close = np.nan_to_num(M.close)
    for s, eq, borrowed in zip(d["s"].to_numpy(int), d["equity"].to_numpy(float), d["borrowed"].to_numpy(float)):
        out = dict.fromkeys(PARTS, 0.0)
        units[M.settle == s] = 0.0                                                   # paid out at the last price: no gain
        if was is not None:
            h = np.flatnonzero(units)
            v = units[h] * close[s - 1, h]
            g = units[h] * (close[s, h] - close[s - 1, h])
            st = h < S
            out["hedge"] = float(g[~st].sum())
            sh = st & (v < 0)
            out["short"] = float(g[sh].sum())
            lg = st & (v > 0)
            i, v, g = h[lg], v[lg], g[lg]
            if len(i):
                b = np.clip(np.where(np.isfinite(M.beta[s - 1, i]), M.beta[s - 1, i], 1.0), -1, 3)
                a1, a2 = v * b * spy[s], v * (sr[s, group[i]] - sb[s, group[i]] * spy[s])
                own = g - a1 - a2
                flat = float((own / v).sum() * v.mean())
                out |= {"market": float(a1.sum()), "sector": float(a2.sum()), "choice": flat, "size": float(own.sum()) - flat}
        for _, k, q, px, fee in by.get(s, ()):
            units[k] += q
            out["trading"] += q * (close[s, k] - px)
            out["costs"] -= fee
        units[np.abs(units * close[s]) < 1e-6] = 0.0
        out["borrowing"] = -borrowed
        base = was if was else eq - sum(out.values())
        rows.append({k: x / base for k, x in out.items()} | {"all": eq / base - 1})
        was = eq
    return pd.DataFrame(rows, index=d.index)


def summary(x: pd.DataFrame, factors: pd.DataFrame | None = None) -> dict:
    """A year: the sum of each part (simple, not compounded), and what momentum, size and swing factors explain of the stock part, estimated over the whole stretch."""
    yrs = len(x) / 252
    out = {"parts": {k: round(float(x[k].sum() / yrs), 4) for k in PARTS}, "all": round(float(x["all"].sum() / yrs), 4), "left_over": round(float((x["all"] - x[list(PARTS)].sum(axis=1)).abs().max()), 9)}
    if factors is not None and len(x) > 250:
        f = factors.reindex(x.index).fillna(0.0)
        y = x["choice"] + x["size"]
        w = np.linalg.lstsq(np.column_stack([np.ones(len(x)), f]), y, rcond=None)[0]
        out["factors"] = {c: round(float(b * f[c].sum() / yrs), 4) for c, b in zip(f, w[1:])} | {"beyond all of them": round(float(w[0] * 252), 4)}
    return out

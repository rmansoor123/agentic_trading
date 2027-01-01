"""What the scores know and what is left of it after costs. Measured on 2017 to 2020 and 2021 to 2026; both were looked at in earlier phases, so this shows consistency, not proof."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.lab import evidence as V, execution as X

PERIODS = (("early", "2017-01-01", "2020-12-31"), ("late", "2021-01-01", "2099-01-01"))
TOPS, MAIN = (10, 20, 50), 20
PERSONA = {5: "swing", 10: "swing", 21: "momentum", 42: "momentum", 63: "position"}
GROUPS = {"market": "Market", "sector": "Sector", "dollars": "Dollars traded a day", "swings": "Daily swings", "report": "Earnings report"}


def order(x: np.ndarray, d: np.ndarray) -> np.ndarray:
    """Rows by day, within a day by x, ties as they came: np.lexsort((x, d)), several times faster because a day is a small whole number."""
    o = np.argsort(x, kind="stable")
    return o[np.argsort(d[o].astype("int16" if len(d) == 0 or d.max() < 32_000 else "int64"), kind="stable")]


class Days:
    """Rows sorted by day; everything per day goes through this, so that it is done once and fast."""

    def __init__(self, date: np.ndarray):
        self.names, self.code = np.unique(date, return_inverse=True)
        if (np.diff(self.code) < 0).any():
            raise ValueError("rows must be sorted by day")
        self.n = len(self.names)
        self.row = {p: np.array([a <= x <= b for x in self.names.tolist()])[self.code] for p, a, b in PERIODS}      # which rows belong to a period

    def rank(self, x: np.ndarray, ok: np.ndarray) -> np.ndarray:
        """Places 1..n among the rows that count, averaged over ties, around the middle (0)."""
        out = np.full(len(x), np.nan)
        i = np.flatnonzero(ok)
        if not len(i):
            return out
        d = self.code[i]
        o = order(x[i], d)
        d, v, i = d[o], x[i][o], i[o]
        size = np.bincount(d, minlength=self.n)
        begin = np.r_[0, np.cumsum(size)[:-1]]
        place = np.arange(len(d)) - begin[d] + 1.0
        new = np.r_[True, (d[1:] != d[:-1]) | (v[1:] != v[:-1])]
        g = np.cumsum(new) - 1
        out[i] = (np.bincount(g, place) / np.bincount(g))[g] - (size[d] + 1) / 2
        return out

    def corr(self, a: np.ndarray, b: np.ndarray, ok: np.ndarray, least: int = 20) -> pd.Series:
        """Correlation of a and b on each day, both with their day's mean taken out."""
        d = self.code[ok]
        a, b = a[ok].astype(float), b[ok].astype(float)
        n = np.bincount(d, minlength=self.n)
        s = lambda v: np.bincount(d, v, minlength=self.n)
        with np.errstate(all="ignore"):
            ma, mb = s(a) / n, s(b) / n
            r = (s(a * b) / n - ma * mb) / np.sqrt((s(a * a) / n - ma ** 2) * (s(b * b) / n - mb ** 2))
        return pd.Series(np.where(n >= least, r, np.nan), self.names).dropna()

    def best(self, x: np.ndarray, ok: np.ndarray, k: int) -> np.ndarray:
        """True for the k largest of each day; days with fewer than four times as many are left out."""
        i = np.flatnonzero(ok)
        d = self.code[i]
        o = order(-x[i], d)
        d, i = d[o], i[o]
        size = np.bincount(d, minlength=self.n)
        place = np.arange(len(d)) - np.r_[0, np.cumsum(size)[:-1]][d]
        out = np.zeros(len(x), bool)
        out[i[(place < k) & (size[d] >= 4 * k)]] = True
        return out


def sure(x, day, hold: int, n: int = 5) -> dict | None:
    b = V.bootstrap(pd.Series(np.asarray(x, float)), pd.Series(np.asarray(day, object)), hold, draws=4000) if len(x) else None
    return None if b is None else {k: round(float(b[k]), n) for k in ("mean", "low", "high", "p")}


def split(x: pd.Series, hold: int, n: int = 5) -> dict:
    """A daily number in both periods: mean, range, chance of luck."""
    return {k: sure(x[(x.index >= a) & (x.index <= b)], x.index[(x.index >= a) & (x.index <= b)], hold, n) for k, a, b in PERIODS}


def skill(D: Days, s: np.ndarray, y: np.ndarray, hold: int, some: np.ndarray | None = None) -> dict:
    """Rank correlation of a score with what followed, day by day: both periods, by year, and how steady."""
    ok = np.isfinite(s) & np.isfinite(y) & (True if some is None else some)
    d = D.corr(D.rank(s, ok), D.rank(y, ok), ok)
    year = d.groupby(d.index.str[:4]).mean()
    return {**split(d, hold), "years": {k: round(float(v), 4) for k, v in year.items()}, "steady": round(float(d.mean() / d.std()), 3) if len(d) > 2 else None}


def cost(z: pd.DataFrame, hold: int, side: int, hard: bool = False, times: float = 1.0) -> np.ndarray:
    c = 2 * X.one_way(z["dollars"], z["vol_21"])
    if side < 0:
        c = c + (X.borrow_hard if hard else X.borrow_rate)(z["si"], z["dollars"]) * hold / X.YEAR
    return times * c


def picks(D: Days, z: pd.DataFrame, s: np.ndarray, hold: int, k: int = MAIN, full: bool = True) -> dict:
    """The k best as buys, the k worst as shorts, every day: how many led the average stock, and what a trade made, before and after costs. z: ret, ex (against the average stock), dollars, vol_21, si."""
    day, ret, ex, out = D.code, z["ret"].to_numpy(float), z["ex"].to_numpy(float), {}
    for side, name in ((1, "buy"), (-1, "short")):
        m = D.best(side * s, np.isfinite(s), k)
        q = m & np.isfinite(ret)
        c = cost(z[q], hold, side)
        r = {"picks": int(m.sum()), "unknown": int((m & ~np.isfinite(ret)).sum())}
        for p, _, _ in PERIODS:
            w = D.row[p][q]
            net, lead = side * ret[q][w] - c[w], side * ex[q][w]
            r[p] = {"net": sure(net, D.names[day[q][w]], hold), "ex": sure(lead - c[w], D.names[day[q][w]], hold), "right": round(float((lead > 0).mean()), 4) if w.any() else None, "won": round(float((net > 0).mean()), 4) if w.any() else None}
            if full:
                r[p] |= {"before": sure(side * ret[q][w], D.names[day[q][w]], hold), "double": sure(net - c[w], D.names[day[q][w]], hold)}
                if side < 0:
                    r[p]["hard"] = sure(side * ret[q][w] - cost(z[q][w], hold, side, True), D.names[day[q][w]], hold)
        out[name] = r
    return out


def change(D: Days, sid: np.ndarray, s: np.ndarray, k: int = MAIN) -> float:
    """Share of the k best that were not among them the session before."""
    m = D.best(s, np.isfinite(s), k)
    t = pd.DataFrame({"d": D.code[m], "sid": sid[m]})
    have = set(zip(t["d"], t["sid"]))
    first = t["d"].min()
    new = [(d - 1, x) not in have for d, x in zip(t["d"], t["sid"]) if d > first]
    return round(float(np.mean(new)), 4)


def calibration(D: Days, said: np.ndarray, was: np.ndarray, chance: bool) -> dict:
    """What was said against what came, in tenths of everything said in a period; for chances also the squared error against always saying the usual share of the years before."""
    out = {}
    for p, _, _ in PERIODS:
        m = np.isfinite(said) & np.isfinite(was) & D.row[p]
        x, y = said[m].astype(float), was[m].astype(float)
        if len(x) < 1000:
            continue
        t = np.minimum((pd.Series(x).rank(pct=True).to_numpy() * 10).astype(int), 9)
        rows = [[round(float(x[t == k].mean()), 5), round(float(y[t == k].mean()), 5)] for k in range(10)]
        out[p] = {"tenths": rows, "slope": round(float(np.cov(x, y)[0, 1] / x.var()), 3) if x.var() > 0 else None, "said": round(float(x.mean()), 5), "was": round(float(y.mean()), 5)}
        if chance:
            base = y.mean() * (1 - y.mean())
            out[p]["skill"] = round(float(1 - np.mean((x - y) ** 2) / base), 5)
    return out


def taken_out(D: Days, s: np.ndarray, others: np.ndarray, ok: np.ndarray) -> np.ndarray:
    """What is left of a score once the others explain what they can, day by day."""
    out = np.full(len(s), np.nan)
    i = np.flatnonzero(ok)
    edges = np.r_[0, np.flatnonzero(np.diff(D.code[i])) + 1, len(i)]
    for a, b in zip(edges[:-1], edges[1:]):
        if b - a >= 50:
            A = np.column_stack([others[i[a:b]], np.ones(b - a)])
            out[i[a:b]] = s[i[a:b]] - A @ np.linalg.lstsq(A, s[i[a:b]], rcond=None)[0]
    return out


def later(sid: np.ndarray, session: np.ndarray, s: np.ndarray, wait: int) -> np.ndarray:
    """The score each row had `wait` sessions before (NaN if it was not there): entering `wait` sessions late."""
    if not wait:
        return s
    x = pd.Series(s, pd.MultiIndex.from_arrays([pd.factorize(sid)[0], session]))
    return x.reindex(pd.MultiIndex.from_arrays([x.index.get_level_values(0), session - wait])).to_numpy()


def supported(ic: dict, p: dict) -> dict:
    """In both periods: rank correlation above zero with its range, and the best 20 make money after costs with theirs. For each side."""
    good = lambda r: bool(r and r["low"] > 0)
    knows = all(good(ic[k]) for k, _, _ in PERIODS)
    money = {s: all(good(p[s][k]["net"]) for k, _, _ in PERIODS) for s in ("buy", "short")}
    return {"knows": knows, **{s: knows and money[s] for s in money}, "word": {s: "supported" if knows and money[s] else "information, not money" if knows else "nothing" for s in money}}

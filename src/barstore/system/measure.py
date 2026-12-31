"""How a rule is measured: the only place, for every strategy old and new. Change it here and rerun docs/research/code/library_round2.py.

One trade     decided on a close, entered at the next close, left after `hold` sessions, or at the first close past its stop or target. If the stock stops trading, the last price counts.
Again         a stock already held is not bought again, except that a month-end rule renews it at the next month end.
Compared with the average eligible stock bought the same day and held as long (`ex`), and SPY (`spy`). For shorts the sign is turned.
Certainty     t: the monthly averages of `ex` against how much they vary, reduced for trades longer than a month because those overlap.
Verdict       works / unsure / fails, see `verdict`."""
from __future__ import annotations

import numpy as np
import pandas as pd

FIRST, CUT = "2014-01-01", "2021-01-01"                # the years measured, and where they are split in two
SURE, WORTH = 3.0, 0.005                               # t needed to call a rule working; the smallest edge a trade worth having (0.5 points)
RENEW = 4                                              # a month can be this many sessions shorter than the holding time
LEAST = 50                                             # fewer finished trades than this are not judged
VERDICT = {"works": "Works", "unsure": "Too uncertain to tell", "fails": "Does not work"}


class Ruler:
    """Prices and yardsticks of one universe (all stocks, or a small set of funds)."""

    def __init__(self, close: pd.DataFrame, ok: pd.DataFrame, spy: pd.Series, mend: np.ndarray):
        self.P, self.last, self.ok, self.cols = close.to_numpy(), close.ffill().to_numpy(), ok.to_numpy(), np.array(close.columns, object)
        self.I, self.T, self.SP, self.mend = np.array(close.index), len(close), spy.to_numpy(), mend
        self.jumps = np.cumsum((close.pct_change(fill_method=None).abs() >= 1.5).to_numpy(), 0)              # wrong prices: no trade spans one
        self._held: dict[int, np.ndarray] = {}

    def average(self, h: int) -> np.ndarray:
        """Return of the average eligible stock bought at each close and held h sessions; eligibility is judged the day before, as for a trade."""
        if h not in self._held:
            out = np.full(self.T, np.nan)
            if h == 0:
                out[:] = 0.0
            else:
                f = self.last[h:] / self.P[:-h] - 1
                f[(self.jumps[h:] - self.jumps[:-h]) > 0] = np.nan
                f[~np.vstack([np.zeros((1, f.shape[1]), bool), self.ok[: self.T - h - 1]])] = np.nan
                with np.errstate(all="ignore"):
                    n = np.isfinite(f).sum(1)
                    out[: self.T - h] = np.where(n > 0, np.nansum(f, 1) / np.maximum(n, 1), np.nan)
            self._held[h] = out
        return self._held[h]


def trades(ru: Ruler, s, first: str = FIRST) -> pd.DataFrame:
    """Every trade of one rule since `first`. s: side, sig, hold, stop, target (multiple of the risk), goal (a price), n, name. `state`: closed, open, or new (enters at the next close).
    `counted`: old enough to have run its full time; only these make the record."""
    P, I, T, side, hold = ru.last, ru.I, ru.T, s.side, s.hold
    sig = s.sig.copy()
    sig[: np.searchsorted(I, first)] = False
    j, i = np.nonzero(sig.T)
    gap = hold - RENEW if len(i) and hold > RENEW and ru.mend[np.unique(i)].all() else hold
    keep, lj, li = np.zeros(len(i), bool), -1, -10**9
    for k in range(len(i)):
        if j[k] != lj or i[k] > li + gap:
            keep[k] = True
            lj, li = j[k], i[k]
    i, j = i[keep], j[keep]
    en = np.minimum(i + 1, T - 1)
    at = np.minimum(en[:, None] + np.arange(hold + 1), T - 1)
    path = P[at, j[:, None]]
    left = np.where(i + 1 < T, np.minimum(hold, T - 1 - en), -1)                # sessions held so far; -1: not entered yet
    fine = np.isfinite(ru.P[en, j]) & np.isfinite(path).all(1) & (ru.jumps[at[:, -1], j] == ru.jumps[en, j])
    none = np.full(len(i), np.nan)
    lv, gl = (none if x is None else x[i, j] for x in (s.stop, s.goal))
    risk = side * (path[:, 0] - lv)
    if s.stop is not None:
        fine &= risk > 0
    if s.goal is not None:
        fine &= side * (gl - path[:, 0]) > 0
    tg = np.where(np.isfinite(gl), gl, path[:, 0] + side * (s.target or np.nan) * risk)
    i, j, en, path, left, lv, tg = (x[fine] for x in (i, j, en, path, left, lv, tg))
    with np.errstate(invalid="ignore"):
        hit = (side * (path[:, 1:] - lv[:, None]) <= 0) | (side * (path[:, 1:] - tg[:, None]) >= 0)
    hit &= np.arange(1, hold + 1)[None, :] <= left[:, None]
    done = hit.any(1)
    x = np.where(done, hit.argmax(1) + 1, np.maximum(left, 0))
    r, out = path[np.arange(len(i)), x] / path[:, 0] - 1, np.minimum(en + x, T - 1)
    av = np.zeros(len(i))
    for h in np.unique(x):
        av[x == h] = ru.average(int(h))[en[x == h]]
    return pd.DataFrame({"n": s.n, "name": s.name, "side": "buy" if side > 0 else "short", "ticker": ru.cols[j], "d": I[i], "entry": np.where(left < 0, None, I[en]), "exit": I[out], "price": path[:, 0], "stop": lv, "target": tg,
                         "days": x, "hold": hold, "state": np.where(left < 0, "new", np.where(done | (left >= hold), "closed", "open")), "r": side * r, "ex": side * (r - av), "spy": side * (r - (ru.SP[out] / ru.SP[en] - 1)), "counted": i < T - hold - 2})


def certainty(z: pd.DataFrame, hold: int) -> tuple[float, float]:
    """(average month's edge, its standard error)."""
    m = z.groupby(z.d.str[:7]).ex.mean()
    if len(m) <= 12:
        return np.nan, np.nan
    return m.mean(), m.std() / len(m) ** .5 * max(1, hold / 21) ** .5


def verdict(edge: float, error: float, early: float, late: float) -> str:
    """works: ahead of the average stock in both halves, t of 3 or more. fails: t of -2 or less, or even 2 standard errors up the edge stays under half a point a trade.
    unsure: everything between; a real edge could be hiding in the noise."""
    if not np.isfinite(error) or error == 0:
        return "unsure"
    if edge / error >= SURE and early > 0 and late > 0:
        return "works"
    return "fails" if edge / error <= -2 or edge + 2 * error < WORTH else "unsure"


def record(z: pd.DataFrame, hold: int) -> dict | None:
    """The numbers shown for one rule, in % and points a trade. `need`: the edge a trade this rule would have needed to be called working."""
    z = z[z.counted]
    if len(z) < LEAST:
        return None
    a, b, won, by = z[z.d < CUT], z[z.d >= CUT], z.r > 0, z.groupby(z.d.str[:7]).r
    edge, error = certainty(z, hold)
    early, late = a.ex.mean(), b.ex.mean()
    f = lambda v, k=100: None if pd.isna(v) else round(float(v) * k, 2)
    return {"trades": int(len(z)), "hold": int(hold), "avg": f(z.r.mean()), "win": f(won.mean()), "avg_win": f(z.r[won].mean()), "avg_loss": f(z.r[~won].mean()), "worst_month": f(by.mean()[by.size() >= 5].min()), "vs_spy": f(z.spy.mean()),
            "ex": f(z.ex.mean()), "early": f(early), "late": f(late), "t": f(edge / error if error else np.nan, 1), "need": f(SURE * error), "grade": verdict(edge, error, early if len(a) else late, late)}

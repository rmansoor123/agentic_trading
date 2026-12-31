"""Two questions kept apart: will a stock make a big move at all, and if it does, which way? A wrong answer to the second hides a right answer to the first when both are asked at once, as movers.py did.

Rules fixed on 2026-12-31 before any result was seen
  Horizons     5, 10, 21, 63 and 126 sessions from the next open.
  Big, fixed   the price is at some moment 10%, 15%, 20%, 30% or 40% (in that order) away from the entry, up or down.
  Big, own     the same distance measured in the stock's own swings: twice its usual daily swing of the last 21 sessions times the square root of the horizon. A quiet stock can make one too.
  Potential    did it make a big move, either way. Compared with the plain guess that jumpy stocks go on being jumpy (the 21-day swings alone).
  Direction    among those that made one on one side only: up or down. Stocks that did both are left out and counted.
  Score        a weighted sum of the places (0 to 1) of all features among the stocks of the day. The weights are learned once by least squares with one fixed brake (BRAKE), on every fifth session of 2014 to 2020,
               without the days whose outcome reaches into 2021.
  Check        2021 to 2026. movers.py looked at these years on 2026-12-31 with another question, so they are not untouched.
  Order        how often the score puts a random pair of the day in the right order: 50% is a coin.
  Use          of the fifth with the most potential each day, the tenth with the best direction score is the buy list and the tenth with the worst the short list: return after costs, against the average stock.
Direction counts as shown when the order and the return on that side both hold in the check with a chance of luck under 5%."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.lab import engine as E, evidence as V
from barstore.opportunity import movers as M, store

SIZES = {5: .10, 10: .15, 21: .20, 63: .30, 126: .40}
OWN, STEP, BRAKE, SPLIT = 2.0, 5, 0.02, "2021-01-01"
USED = [*M.USED, "vol_21"]
OUT = [f"{k}_{h}" for h in SIZES for k in ("mfe", "mae", "ret", "avg", "state")]


def sample(root, step: int = STEP) -> pd.DataFrame:
    parts = []
    for y in store.years(root):                                        # year by year, so that the whole table is never in memory
        z = store.read(root, features=[*USED, "dollars"] if "dollars" not in USED else USED, outcomes=OUT, first=y, last=y)
        parts.append((y, z))
    days = np.sort(np.concatenate([z["date"].unique() for _, z in parts]))
    keep = set(days[::step])
    return pd.concat([z[z["date"].isin(keep)] for _, z in parts], ignore_index=True)


def moves(z: pd.DataFrame, h: int, own: bool) -> pd.DataFrame:
    """up, down: did it get that far (NaN without a usable outcome)."""
    ok = store.usable(z[f"state_{h}"])
    size = OWN * z["vol_21"] * np.sqrt(h) if own else SIZES[h]
    ok = ok & z["vol_21"].gt(0)
    return pd.DataFrame({"up": (z[f"mfe_{h}"] >= size).where(ok), "down": (z[f"mae_{h}"] <= -size).where(ok)}, z.index).astype("float32")


def design(z: pd.DataFrame) -> np.ndarray:
    """Places of the day, around zero; an unknown feature counts as average."""
    return (z.groupby("date")[USED].rank(pct=True) - 0.5).fillna(0.0).to_numpy("float32")


def learn(X: np.ndarray, y: np.ndarray, day: np.ndarray) -> np.ndarray:
    """Weights for y, measured against the average of its day."""
    ok = np.isfinite(y)
    X, y, day = X[ok].astype("float64"), y[ok].astype("float64"), pd.factorize(day[ok])[0]
    n = np.bincount(day)
    y = y - (np.bincount(day, y) / n)[day]
    return np.linalg.solve(X.T @ X / len(X) + BRAKE * np.eye(X.shape[1]), X.T @ y / len(X))


def order(s: np.ndarray, y: np.ndarray, day: np.ndarray) -> pd.Series:
    """Per day: the share of pairs (one that did, one that did not) with the first ranked higher."""
    ok = np.isfinite(y) & np.isfinite(s)
    q = pd.DataFrame({"s": s[ok], "y": y[ok] > 0, "d": day[ok]})
    q["r"] = q.groupby("d")["s"].rank()
    g = q.groupby("d")
    n, k, r = g.size(), g["y"].sum(), q["r"].where(q["y"]).groupby(q["d"]).sum()
    return ((r - k * (k + 1) / 2) / (k * (n - k))).where((k >= 3) & (n - k >= 3)).dropna()


def sure(daily: pd.Series, h: int, middle: float = 0.5) -> dict | None:
    """Mean of a daily number with its 95% range and the chance of luck, days in blocks as long as the horizon."""
    b = V.bootstrap(daily - middle, pd.Series(daily.index, daily.index), h) if len(daily) else None
    return None if b is None else {"mean": round(float(b["mean"] + middle), 4), "low": round(float(b["low"] + middle), 4), "high": round(float(b["high"] + middle), 4), "p": round(float(b["p"]), 4)}


def study(z: pd.DataFrame) -> list[dict]:
    """One row for each horizon and size."""
    X, day, out = design(z), z["date"].to_numpy(str), []
    days, swing = np.sort(np.unique(day)), z.groupby("date")["vol_21"].rank(pct=True).to_numpy()
    for h in SIZES:
        old = np.isin(day, days[days < SPLIT][:-(h // STEP + 2)])
        new = day >= SPLIT
        for own in (False, True):
            m = moves(z, h, own)
            up, down = m["up"].to_numpy(), m["down"].to_numpy()
            big = np.where(np.isfinite(up), np.fmax(up, down), np.nan)
            way = np.where((big > 0) & (up != down), up, np.nan)
            a, b = learn(X[old], big[old], day[old]), learn(X[old], way[old], day[old])
            pot, lean = X @ a, X @ b
            r = {"h": h, "size": "own" if own else SIZES[h], "rows": int(np.isfinite(big[new]).sum())}
            for name, w in (("learn", old), ("check", new)):
                n = np.isfinite(big) & w
                top = lambda s: pd.Series(s[n]).groupby(day[n]).rank(pct=True).to_numpy() > .9
                r[name] = {"moved": round(float(big[n].mean()), 4), "both": round(float(((up > 0) & (down > 0))[n].mean()), 4), "up_share": round(float(np.nanmean(way[w])), 4),
                           "top": round(float(big[n][top(pot)].mean()), 4), "top_plain": round(float(big[n][top(swing)].mean()), 4),
                           "potential": sure(order(pot[w], big[w], day[w]), h), "plain": sure(order(swing[w], big[w], day[w]), h), "direction": sure(order(lean[w], way[w], day[w]), h)}
                r[name]["lists"] = lists(z, pot, lean, w, h)
            r["shown"] = [s for s in ("buy", "short") if _shown(r["check"], s)]
            r["why_potential"], r["why_direction"] = heavy(a), heavy(b)
            out.append(r)
    return out


def _shown(c: dict, side: str) -> bool:
    d, x = c["direction"], c["lists"][side]
    return bool(d and x and d["p"] < .05 and d["mean"] > .5 and x["ex"] > 0 and x["p"] < .05)


def heavy(w: np.ndarray, n: int = 6) -> list[dict]:
    return [{"feature": USED[i], "weight": round(float(w[i]), 4)} for i in np.argsort(-np.abs(w))[:n]]


def lists(z: pd.DataFrame, pot: np.ndarray, lean: np.ndarray, w: np.ndarray, h: int) -> dict:
    q = z.loc[w, ["ticker", "date", "dollars", f"ret_{h}", f"avg_{h}", f"state_{h}"]].assign(pot=pot[w], lean=lean[w])
    q = q[q.groupby("date")["pot"].rank(pct=True) > .8]
    place, out = q.groupby("date")["lean"].rank(pct=True), {}
    for name, side, pick in (("buy", 1, place > .9), ("short", -1, place <= .1)):
        x = q[pick]
        x = x[store.usable(x[f"state_{h}"])]
        cost = 2 * E.costs(x["dollars"].to_numpy()) + (E.BORROW * h / 252 if side < 0 else 0)
        ex, net = side * x[f"avg_{h}"] - cost, side * x[f"ret_{h}"] - cost
        b = V.bootstrap(ex, x["date"], h)
        out[name] = b and {"rows": len(x), "net": round(float(net.mean()), 4), "ex": round(float(ex.mean()), 4), "low": round(float(b["low"]), 4), "high": round(float(b["high"]), 4), "p": round(float(b["p"]), 4), "win": round(float((net > 0).mean()), 3)}
    return out

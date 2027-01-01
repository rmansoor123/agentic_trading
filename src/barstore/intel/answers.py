"""Six questions about a stock and a holding time, each with its own answer, never mixed: will it make a large move (potential), which way (direction), how large (magnitude), how soon (duration),
is waiting for a better price likely to pay (timing), and how far does it go wrong on the way (downside). Rules: docs/research/2027-01-01-phase-4-rules.md, part A, written before any result.

Large move within h sessions from the next open, both on the same side: absolute, at least SIZES[h]; and relative, the move beyond the market's part is at least OWN of the stock's usual swings times the square root of h.
Weights are learned once on 2014 to 2020 (opportunity/waves.py learn, its one brake). What the years after say about each answer is in answers.json; an answer that did not beat its simple rival there is marked so."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from barstore.opportunity import waves as P

SIZES = {5: .10, 10: .15, 21: .20, 42: .25, 63: .30, 126: .40, 252: .60}
OWN = 2.0
EDGE = 1e-6                                             # a fall of exactly 20% counts, whatever the last digit of the computer says
EXTRA = ("micro_up_size", "short_up_size", "medium_up_size", "long_up_size")       # how far the stock already is in a wave, in its own swings
USED = [*P.USED, *EXTRA]
# name -> (the yes or no or number that is learned, the simple rival: a feature and its sign)
QUESTIONS = {"potential": ("large", ("vol_21", 1)), "direction": ("way", ("r_126", 1)), "magnitude": ("size", ("vol_21", 1)), "duration": ("when", ("vol_21", 1)),
             "dip": ("dip", ("r_5", 1)), "pop": ("pop", ("r_5", -1)), "fall": ("fall", ("vol_21", 1)), "rise": ("rise", ("vol_21", 1))}
WORDS = {"potential": "Large move, either way", "direction": "Up rather than down", "magnitude": "Size of the largest move", "duration": "How late the largest move comes", "dip": "Cheaper first (buys)", "pop": "Dearer first (shorts)",
         "fall": "How far it falls on the way", "rise": "How far it rises on the way"}
ALIKE = ("m_spy_200", "m_vol", "m_above50", "s_63", "i_63", "r_5", "r_21", "r_126", "hi_252", "d_50", "vol_21", "v_trend", "e_age", "tight", "adx", "short_up_size", "medium_up_size")
MARKET = ALIKE[:3]
NEIGHBOURS = 200


def first(h: int) -> int:
    """The part of a holding time in which a better price would have to come: its first fifth."""
    return math.ceil(h / 5)


def follow(w: dict, own: np.ndarray, sd: np.ndarray, t: np.ndarray, j: np.ndarray, horizons=tuple(SIZES), doubted: np.ndarray | None = None, lost_at: np.ndarray | None = None) -> dict[str, np.ndarray]:
    """What the price did after each row. w: open, high, low, close (dates x stocks, NaN where not traded); own: running return beyond the market's part; sd: usual swing known that day.
    Per horizon: up_h, dn_h large move that way; size_h largest move beyond the market in own swings (root of h taken out); when_h its session divided by h; dip_h, pop_h: half a swing below, above the entry within the first fifth.
    Yes, no, or unknown (NaN): a window that is not over, or has a doubtful price day after the entry, or runs past the end of a record that stops without proof, says neither. doubted[k]: doubtful days of each stock before session k;
    lost_at: for each stock the last session of a record that stops without proof (T: none). After a proven ending nothing more can happen, which is known."""
    O, H, L = w["open"], w["high"], w["low"]
    T, n, deep = len(O), len(t), max(horizons)
    e = np.where(t + 1 < T, O[np.minimum(t + 1, T - 1), j], np.nan)
    s, o0 = sd[t, j], own[t, j]
    top, bottom = np.full(n, -np.inf), np.full(n, np.inf)
    hi, lo, hi_at, lo_at = np.zeros(n), np.zeros(n), np.ones(n, "int16"), np.ones(n, "int16")
    out, early = {}, {}
    marks = {first(h) for h in horizons}
    for k in range(1, deep + 1):
        i, there = np.minimum(t + k, T - 1), t + k < T
        top, bottom = np.fmax(top, np.where(there, H[i, j], np.nan)), np.fmin(bottom, np.where(there, L[i, j], np.nan))
        x = np.where(there, own[i, j] - o0, np.nan)
        m = x > hi
        hi[m], hi_at[m] = x[m], k
        m = x < lo
        lo[m], lo_at[m] = x[m], k
        if k in marks:
            early[k] = (top.copy(), bottom.copy())
        if k not in horizons:
            continue
        unit = s * k ** .5
        over = t + k < T
        if doubted is not None:
            over &= doubted[np.minimum(t + k + 1, T), j] == doubted[np.minimum(t + 2, T), j]
        if lost_at is not None:
            over &= t + k <= lost_at[j]
        f = lambda v: np.where(over & np.isfinite(e) & np.isfinite(unit), v, np.nan).astype("float32")
        out[f"up_{k}"] = f((top / e - 1 >= SIZES[k] - EDGE) & (hi >= OWN * unit - EDGE))
        out[f"dn_{k}"] = f((bottom / e - 1 <= -SIZES[k] + EDGE) & (lo <= -OWN * unit + EDGE))
        out[f"size_{k}"] = f(np.maximum(hi, -lo) / unit)
        out[f"when_{k}"] = f(np.where(hi >= -lo, hi_at, lo_at) / k)
        a, b = early[first(k)]
        near = .5 * s * first(k) ** .5
        out[f"dip_{k}"], out[f"pop_{k}"] = f(b <= e * (1 - near)), f(a >= e * (1 + near))
    return out


def unproven(D) -> np.ndarray:
    """For each stock of D the last session of its record when that stops without proof, else T."""
    end = D.T - 1 - np.argmax(D.o.notna().to_numpy()[::-1], 0)
    return np.where(D.lost, end, D.T)


def target(z: pd.DataFrame, q: str, h: int) -> tuple[np.ndarray, np.ndarray]:
    """(the number that is learned, yes or no for checking the order). Rows without a usable outcome are NaN. Numbers are checked as above or below the middle stock of the day."""
    ok = z[f"ok_{h}"].to_numpy(bool)
    up, dn = z[f"up_{h}"].to_numpy(float), z[f"dn_{h}"].to_numpy(float)
    kind = QUESTIONS[q][0]
    if kind == "large":
        y = np.where(ok, np.fmax(up, dn), np.nan)
        return y, y
    if kind == "way":
        y = np.where(ok & (np.fmax(up, dn) > 0) & (up != dn), up, np.nan)
        return y, y
    if kind in ("dip", "pop"):
        y = np.where(ok, z[f"{kind}_{h}"].to_numpy(float), np.nan)
        return y, y
    x = {"size": lambda: z[f"size_{h}"].clip(0, 10), "when": lambda: z[f"when_{h}"], "fall": lambda: (-z[f"mae_{h}"]).clip(0, 1), "rise": lambda: z[f"mfe_{h}"].clip(0, 2)}[kind]()
    x = x.where(ok)
    yes = (x > x.groupby(z["date"]).transform("median")).where(x.notna())
    return x.to_numpy(float), yes.to_numpy(float)


def design(z: pd.DataFrame, used=USED) -> np.ndarray:
    """Places of the day around zero; an unknown fact counts as average."""
    return (z.groupby("date")[list(used)].rank(pct=True) - .5).fillna(0.0).to_numpy("float32")


def shipped() -> dict:
    f = Path(__file__).with_name("answers.json")
    return json.loads(f.read_text()) if f.exists() else {}


def tenths(score: np.ndarray, day: np.ndarray, parts: int = 10) -> np.ndarray:
    return np.clip(np.ceil(pd.Series(score).groupby(day).rank(pct=True).to_numpy() * parts), 1, parts).astype(int)


def tonight(day: pd.DataFrame, book: dict) -> pd.DataFrame:
    """For every stock of one evening: the place (0 to 100) of each answer and horizon. day: the facts of USED by ticker."""
    z = day.assign(date="x")
    X, out = design(z, book["used"]), {}
    for h, x in book["horizons"].items():
        for q, w in x["weights"].items():
            out[f"{q}_{h}"] = 100 * pd.Series(X @ np.array(w, "float32")).rank(pct=True).to_numpy()
    return pd.DataFrame(out, day.index)


def expect(places: pd.Series, side: int, h: int, book: dict) -> dict:
    """What followed stocks with places like these in 2021 to 2026, years the weights had not seen, in numbers. Chances come from past cases; they are not promises."""
    x = book["horizons"][str(h)]
    at = lambda q, n=10: min(n - 1, max(0, math.ceil(places[f"{q}_{h}"] / 100 * n) - 1))
    a, b = at("potential"), at("direction", 5)
    up, dn = x["grid_up_check"][a][b], x["grid_dn_check"][a][b]
    wait, hurt = ("dip", "fall") if side > 0 else ("pop", "rise")
    place = lambda q, flip=False: round(float(100 - places[f"{q}_{h}"] if flip else places[f"{q}_{h}"]), 1)
    return {"h": h, "size_needed": SIZES[h], "with": up if side > 0 else dn, "against": dn if side > 0 else up, "base_with": x["base_up_check" if side > 0 else "base_dn_check"], "base_against": x["base_dn_check" if side > 0 else "base_up_check"],
            "size": x["magnitude_check"][at("magnitude")], "when": x["duration_check"][at("duration")], "better_price": x[f"{wait}_check"][at(wait)], "better_usual": round(float(np.mean(x[f"{wait}_check"])), 4),
            "hurt": x[f"{hurt}_check"][at(hurt)], "places": {"potential": place("potential"), "direction": place("direction", side < 0), "magnitude": place("magnitude"), "duration": place("duration"), "wait": place(wait), "risk": place(hurt)},
            "beats": {k: x["beats"][q] for k, q in (("potential", "potential"), ("direction", "direction"), ("magnitude", "magnitude"), ("duration", "duration"), ("wait", wait), ("risk", hurt))}}


def similar(today: pd.DataFrame, names: list[str], library: pd.DataFrame, holds=(21, 63, 126)) -> dict[str, dict]:
    """For some stocks of one evening: what followed the 200 most similar moments of 2014 to 2020. today: the facts of ALIKE for every stock of the evening, by ticker."""
    if not len(names) or library.empty:
        return {}
    Q = alike(today.assign(date="x"))[[today.index.get_loc(t) for t in names]]
    X = library[[f"x{i}" for i in range(Q.shape[1])]].to_numpy("float32")
    near, out = nearest(X, Q, pd.factorize(library["ticker"].astype(str) + library["date"].str[:7])[0]), {}
    for t, i in zip(names, near):
        q = library.iloc[i[i >= 0]]
        out[t] = {"cases": len(q), "holds": {str(h): {"range": [round(float(v), 4) for v in q[f"ret_{h}"].quantile([.1, .5, .9])], "ahead": round(float(q[f"avg_{h}"].mean()), 4), "rose": round(float((q[f"ret_{h}"] > 0).mean()), 3), "up": round(float(q[f"up_{h}"].mean()), 3), "down": round(float(q[f"dn_{h}"].mean()), 3)} for h in holds},
                  "closest": [{"t": r["ticker"], "d": r["date"], **{f"r{h}": round(float(r[f"ret_{h}"]), 4) for h in holds}} for r in q.head(5).to_dict("records")]}
    return out


def alike(z: pd.DataFrame) -> np.ndarray:
    """The facts two moments are compared by, each on a like scale: the market's by their usual spread, the stock's by their place among the stocks of the day."""
    g = z.groupby("date")
    a = np.column_stack([((z["m_spy_200"]) / .07).clip(-3, 3), ((z["m_vol"] - .01) / .006).clip(-3, 3), ((z["m_above50"] - .55) / .2).clip(-3, 3)]).astype("float32") / 2
    b = (g[list(ALIKE[3:])].rank(pct=True).fillna(.5) - .5).to_numpy("float32") * 3.46                          # a place has a spread of 0.289
    return np.hstack([np.nan_to_num(a), b]).astype("float32")


def nearest(X: np.ndarray, Q: np.ndarray, block: np.ndarray, k: int = NEIGHBOURS, chunk: int = 128) -> np.ndarray:
    """For every row of Q the k closest rows of X, at most one for each value of `block` (a stock and month)."""
    size, out = (X * X).sum(1), np.empty((len(Q), k), "int64")
    for a in range(0, len(Q), chunk):
        q = Q[a: a + chunk]
        d = size - 2 * q @ X.T
        m = min(4 * k, d.shape[1] - 1)
        near = np.argpartition(d, m, axis=1)[:, :m]
        for i in range(len(q)):
            c = near[i][np.argsort(d[i, near[i]], kind="stable")]
            _, one = np.unique(block[c], return_index=True)
            c = c[np.sort(one)][:k]
            out[a + i] = np.r_[c, np.full(k - len(c), -1)]
    return out

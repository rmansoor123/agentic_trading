"""The order of the board. An opportunity is compared only with others of its side, category and holding time (part E of docs/research/2027-01-01-phase-7-1-and-8-rules.md): first the class of its evidence, then a condition that research found usable, then how ready it is,
then the place its engines give it. There is no score that mixes them, and every lead says in words which of these put it above or below the next one."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.alpha import board as B

GROUP = ["side", "kind", "h"]
CLASS = {B.VALID: 0, B.PAPER: 1, B.RESEARCH: 2, B.OBSERVE: 3}
READY = {"ready": 0, "approaching": 1, "reports first": 2, "too extended": 2, "forming": 3, "deteriorating": 4, "expired": 5, "invalidated": 5}
VIEWS = {"ready": "Ready", "approaching": "Approaching", "forming": "Forming", "gone": "Deteriorating or invalidated"}
VIEW = {"ready": "ready", "approaching": "approaching", "too extended": "approaching", "reports first": "approaching", "forming": "forming"}
WORDS = {B.VALID: "validated", B.PAPER: "it is not validated", B.RESEARCH: "its past cases did not pay in both periods or its entry is not good now", B.OBSERVE: "its engines do not agree enough"}


def view(state: str, kind: str = "") -> str:
    return "forming" if kind == "watch" and state not in ("deteriorating", "invalidated", "expired") else VIEW.get(state, "gone")


def rank(q: pd.DataFrame) -> pd.DataFrame:
    """q: GROUP, ticker, class, ready, order (its place for its side, higher is better), usable (1: a usable condition holds, 0: none is known, -1: one fails). Adds rank, of, above and below (the tickers next to it), why."""
    k = q.assign(_c=q["class"].map(CLASS), _u=-q["usable"].astype(int), _r=q["ready"].map(READY), _o=-q["order"].fillna(-9)).sort_values([*GROUP, "_c", "_u", "_r", "_o", "ticker"], kind="stable")
    out = []
    for _, g in k.groupby(GROUP, sort=False):
        r = g.to_dict("records")
        for i, x in enumerate(r):
            up, dn = r[i - 1] if i else None, r[i + 1] if i + 1 < len(r) else None
            out.append({"rank": i + 1, "of": len(r), "above": up and up["ticker"], "below": dn and dn["ticker"], "why": "; ".join(v for v in (up and f"Below {up['ticker']}: {differs(x, up, False)}", dn and f"Above {dn['ticker']}: {differs(x, dn, True)}") if v) or "The only one of its kind tonight"})
    return q.join(pd.DataFrame(out, index=k.index)) if out else q.assign(rank=0, of=0, above=None, below=None, why="")


def differs(x: dict, y: dict, better: bool) -> str:
    """The first thing that puts x in front of y (better) or behind it."""
    if x["class"] != y["class"]:
        w = y if better else x
        return f"{w['ticker']} has weaker evidence, {WORDS[w['class']]}"
    if x["usable"] != y["usable"]:
        return "the condition this strategy needs holds" if better else "the condition this strategy needs does not hold"
    if x["_r"] != y["_r"]:
        return f"{x['ready']} against {y['ready']}"
    a, b = (50 + 100 * np.nan_to_num(v["order"]) for v in (x, y))
    return f"its engines place it at {a:.0f} of 100, {y['ticker']} at {b:.0f}" if round(a) != round(b) else f"its engines place it {'slightly higher' if better else 'slightly lower'}" if x["_o"] != y["_o"] else "equal; in order of the alphabet"


def shown(q: pd.DataFrame, n: int) -> pd.Series:
    """What the page shows, by the rank it names (rank()): of each side, category and holding time the first n, and the first n that are ready. So nothing is shown while a better ranked one of its kind is not. A stock stands once in each such list and can
    stand in several lists; those are different opportunities. Observations only on the watchlist."""
    on = pd.Series(False, q.index)
    for (_, kind, _), g in q.sort_values([*GROUP, "rank"], kind="stable").groupby(GROUP, sort=False):
        g = (g if kind == "watch" else g[g["class"].ne(B.OBSERVE)]).drop_duplicates("ticker")
        on[g.head(n).index] = True
        on[g[g["ready"].eq("ready")].head(n).index] = True
    return on

"""Which conditions are said to suit which strategy, and what past cases made under them. The conditions were written down before any result (part C of the rules); none was chosen because it worked. A condition changes the order of the board only if its
hypothesis is usable: held in both periods after the correction for all sixteen, and what it picks made money after costs."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from barstore.regime import groups as G, market as M

LEAST = 200                                             # cases in each period before a state is called poor
CONDITION = {                                           # hypothesis -> (strategy, holding times, side, words, what must hold)
    "3": ("momentum", (63,), 1, "Bullish market, forming or confirmed", lambda a: np.isin(a["market"], M.BULL) | np.isin(a["firm"], M.BULL)),
    "4": ("pullback", (5,), 1, "Its group is established or accelerating", lambda a: np.isin(a["group"], G.LEADING)),
    "5": ("breakout", (10,), 1, "Quiet before, and ahead of the market", lambda a: (a["quiet_before"] >= 2 / 3) & (a["ahead"] > 0)),
    "6": ("emerging", (21, 63), 1, "Its strength accelerates and its group is turning up", lambda a: a["faster"] & np.isin(a["group"], (G.RECOVERY, G.EMERGING, G.ACCELERATING))),
    "7": ("pullback", (5,), 1, "Market in a range or unclear", lambda a: np.isin(a["market"], (M.RANGE, M.UNCLEAR))),
    "8": ("reversal", (10,), 1, "Ahead of the market over a month, above its 50-day average", lambda a: (a["ahead_21"] > 0) & (a["d_50"] > 0)),
    "9": ("catalyst", (10,), 1, "Surprise and move both up, group not weak", lambda a: (a["e_beat"] > 0) & (a["e_move"] > 0) & ~np.isin(a["group"], G.WEAK)),
    "10": (None, (21, 42, 63), -1, "Bearish market or weak group", lambda a: np.isin(a["market"], M.BEAR) | np.isin(a["group"], G.WEAK)),
}


def conditions(kind: str, side: str, h: int) -> list[str]:
    """Numbers of the hypotheses about this strategy."""
    s = 1 if side == "buy" else -1
    return [n for n, (k, hs, w, _, _) in CONDITION.items() if w == s and h in hs and k in (None, kind)]


@lru_cache(1)
def shipped() -> dict:
    """What the study found (scripts/ship_phase8.py), or {} before it is there."""
    p = Path(__file__).with_name("study.json")
    return json.loads(p.read_text()) if p.exists() else {}


def past(study: dict, kind: str, side: str, h: int, market: str, group: str) -> list[dict]:
    """Past cases of this strategy in tonight's states: [{what, state, early: [cases, a case after costs, against the average stock], late, poor}]. poor: lost money on average in both periods, LEAST cases or more in each."""
    cells, out = study.get("cells", {}).get(f"{kind}|{side}|{h}", {}), []
    for what, state in (("market", market), ("group", group)):
        c = cells.get(f"{what}|{state}")
        if c:
            out.append({"what": what, "state": state, **c, "poor": all(c[p][0] >= LEAST and c[p][1] is not None and c[p][1] < 0 for p in ("early", "late"))})
    return out


def meets(study: dict, kind: str, side: str, h: int, a: dict) -> list[dict]:
    """The conditions written down for this strategy: [{n, words, met, usable, with, without}], with what past cases made after costs with it and without it in both periods."""
    out = []
    for n in conditions(kind, side, h):
        f = CONDITION[n]
        v = study.get("verdicts", {}).get(n, {})
        p = next((x for x in v.get("parts", []) if x.get("h") in (None, h)), {})
        out.append({"n": int(n), "words": f[3], "met": bool(np.asarray(f[4]({k: np.array([x]) for k, x in a.items()}))[0]), "usable": bool(v.get("usable")), "with": p.get("made"), "without": p.get("made_rest")})
    return out

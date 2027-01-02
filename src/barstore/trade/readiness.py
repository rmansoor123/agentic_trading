"""Is this a good moment, and is the reason still there? An attractive stock is not the same as an attractive entry. Rules: docs/research/2027-01-01-phase-6-1-and-7-rules.md, part F. The study and the evening use the same function."""
from __future__ import annotations

import numpy as np

from barstore.alpha import board as B, engines as E
from barstore.trade import follow as F

STATES = ("invalidated", "expired", "deteriorating", "too extended", "reports first", "approaching", "forming", "ready")
WORDS = {"invalidated": "Thesis broken", "expired": "Time over", "deteriorating": "Getting worse", "too extended": "Too far from its average", "reports first": "Reports earnings first", "approaching": "Close to its breakout", "forming": "Still forming", "ready": "Ready"}
CHANGES = ("new", "strengthening", "unchanged", "weakening", "exhausted", "invalidated")
WORSE, FAR, UP, SOON = .15, 2.0, .10, 2


def look(W, t0, t, j, side: int, h: int, report_in=None) -> dict[str, np.ndarray]:
    """For opportunities first seen in session t0, as they stand at the close of session t: {state: number of STATES, change: number of CHANGES, gain: change of the engine average since t0 on its side, in places of 1, far: units from the 20-session average}."""
    t0, t, j, s = np.asarray(t0), np.asarray(t), np.asarray(j), side
    f = lambda k, i: np.asarray(W[k][i, j], float)
    sd0, sd, c0, c = f("sd", t0), f("sd", t), f("last", t0), f("last", t)
    u = sd0 * h ** .5
    wave = np.asarray(W[f"{B.WAVE[h]}_{'up' if s > 0 else 'dn'}"][t, j])
    avg0, avg, before = s * f("avg", t0), s * f("avg", t), s * f("avg", np.maximum(t - 5, 0))
    lean0, lean = s * f("lean", t0), s * f("lean", t)
    extreme = f("hi20" if s > 0 else "lo20", np.maximum(t - 1, 0))
    with np.errstate(all="ignore"):
        broken = (s * (c / c0 - 1) <= -.75 * u) | (lean < 0)
        over = t - t0 >= h
        tired = np.isin(wave, [B.STATES.index(x) for x in ("deceleration", "exhaustion", "failure or reversal")])
        worse = (avg - before <= -WORSE) | tired
        far = s * (c / f("ma20", t) - 1) / (sd * 20 ** .5)
        ran = s * (c / f("last", np.maximum(t - 1, 0)) - 1) > 3 * sd
        soon = np.zeros(len(j), bool) if report_in is None else np.asarray(report_in, float) <= SOON
        young = (wave == B.STATES.index("formation")) & (s * (c - extreme) <= 0)
        close = s * (extreme / c - 1) <= sd
        state = np.select([broken, over, worse, (far > FAR) | ran, soon, young & close, young], range(7), 7)
        gain = avg - avg0
        change = np.select([broken, wave == B.STATES.index("exhaustion"), t == t0, (gain <= -UP) | (lean < lean0 - 1), (gain >= UP) | (lean > lean0)], [5, 4, 0, 3, 1], 2)
    return {"state": state.astype("int8"), "change": change.astype("int8"), "gain": gain, "far": far, "lean": lean, "tired": tired}


def why(W, t0: int, t: int, j: int, side: int, h: int, r: dict) -> str:
    """One sentence on what changed since an opportunity was first seen. r: one row of look()."""
    s, u = side, float(W["sd"][t0, j]) * h ** .5
    name, moved = CHANGES[int(r["change"])], side * (float(W["last"][t, j]) / float(W["last"][t0, j]) - 1)
    wave = B.STATES[int(W[f"{B.WAVE[h]}_{'up' if s > 0 else 'dn'}"][t, j])]
    if name == "invalidated":
        return f"It went {-moved:.1%} the wrong way, past the level that proves it wrong" if moved <= -.75 * u else "More engines now speak against it than for it"
    if name == "exhausted":
        return "Its wave has run far beyond its average"
    if name == "new":
        return "First seen tonight"
    g = f"its engines stand {abs(100 * r['gain']):.0f} places {'higher' if r['gain'] >= 0 else 'lower'} than on the first evening"
    return f"{g[0].upper() + g[1:]}; the price went {abs(moved):.1%} {'its way' if moved >= 0 else 'against it'}; its wave: {wave}"

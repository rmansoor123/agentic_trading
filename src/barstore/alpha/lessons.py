"""What finished leads and missed moves teach. It sorts them and counts; nothing here changes a model. A change becomes a new version with its own test (PROMOTE)."""
from __future__ import annotations

import pandas as pd

from barstore.alpha import plans as P

PROMOTE = ("The rule is written down before its first result and gets its own version number", "It beats the version in use in both past periods, with a range above zero after correcting for everything tried",
           "It is then followed next to the version in use for at least 20 finished evenings of its holding time, and is ahead with a range above zero", "The user says yes")
REASONS = {"right": "Went as planned", "wrong way": "Made its large move the other way", "poor timing": "Stopped first, then went where it was expected to", "left early": "Target reached, and it then went at least as far again",
           "nothing happened": "No large move either way", "market": "Ahead of the average stock, yet lost money", "slow": "Going the right way when the time was over"}
SIZES = {5: .10, 10: .15, 21: .20, 42: .25, 63: .30}


def reason(status: str, ret: float, ahead: float, best: float, worst: float, risk: float, gain: float) -> str:
    """Why a finished lead ended as it did. Everything on the side of the trade: ret with the plan, ahead held to the end against the average stock, best and worst the furthest it went within the time."""
    if status == P.WORDS[P.REACHED]:
        return "left early" if best >= 2 * gain else "right"
    if status == P.WORDS[P.STOPPED]:
        return "poor timing" if best >= gain else "wrong way" if worst <= -gain else "market" if ahead > 0 else "nothing happened"
    return "slow" if ret > 0 else "market" if ahead > 0 else "nothing happened"


def missed(move: pd.Series, h: int, listed: dict[str, set], known: set, size: float | None = None) -> list[dict]:
    """Every large move of the last h sessions and whether the board had it. move: ticker -> return over them; listed: side -> tickers the board named on that side when they began; known: stocks it looked at then."""
    size, out = size or SIZES[h], []
    for side, s in (("buy", 1), ("short", -1)):
        m = (s * move).dropna()
        for t, v in m[m >= size - 1e-6].sort_values(ascending=False).items():
            other = "short" if side == "buy" else "buy"
            out.append({"ticker": t, "h": h, "side": side, "move": float(s * v), "was": "named" if t in listed[side] else "named the other way" if t in listed[other] else "seen, not named" if t in known else "not looked at"})
    return out


def tally(rows: pd.DataFrame) -> list[dict]:
    """How often each reason came, by category. rows: kind, reason, ret."""
    if rows.empty:
        return []
    g = rows.groupby(["kind", "reason"])["ret"].agg(["size", "mean"]).reset_index()
    return [{"kind": r["kind"], "reason": r["reason"], "n": int(r["size"]), "ret": round(float(r["mean"]), 5)} for r in g.to_dict("records")]


"""How far and how likely, from past opportunities of the same category, side and holding time (trade/study.json, part D of the rules). A share is called a chance only where its forecasts, made year by year, beat the plain average and came true."""
from __future__ import annotations


def tonight(study: dict, kind: str, side: str, h: int, third: int | None, swing: float, close: float) -> dict | None:
    """Past furthest move for and against the trade and the result at the end, as shares of the entry (tenths 1, 2.5, 5, 7.5, 9) and as prices, and how often each distance came before the stop."""
    r = study["ranges"].get(f"{side}|{h}")
    if not r:
        return None
    c, which = r["cells"].get(f"{kind}|{third}"), "stocks that swing as much"
    if c is None:
        c, which = r["cells"].get(f"{kind}|all"), "all of its kind"
    if c is None:
        return None
    s, u = 1 if side == "buy" else -1, swing * h ** .5
    move = lambda k: [round(max(v * u, -.99) if s > 0 else min(v * u, .99), 4) for v in c[k]]
    out = {"cases": c["n"], "of": which, **{k: move(k) for k in ("for", "against", "end")}, "goals": []}
    out["price"] = {k: [round(close * (1 + s * v), 2) for v in out[k]] for k in ("for", "end")}
    for k, share in c["chance"].items():
        goal, stop = k.split("|")
        out["goals"].append({"units": float(goal), "stop": stop, "price": round(close * (1 + s * min(float(goal) * u, .95 if s < 0 else 99)), 2), "share": share, "days": c["days"][k], "forecast": bool(r["forecast"][k]["usable"])})
    return out

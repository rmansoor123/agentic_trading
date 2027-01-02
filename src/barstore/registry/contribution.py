"""Who carries the S&P 500 fund now: how much of a stock's contribution is its size and how much is real strength.
A stock that did exactly what the index did would have given its weight times the index's return: its fair share. What it gave beyond that is its own."""
from __future__ import annotations

import numpy as np
import pandas as pd

MONTH, SPAN = 21, 63
KINDS = {"lasting": "Ahead in all three months", "new": "New: ahead this month, behind in the two before", "fading": "Fading: ahead before, behind this month", "behind": "Behind in all three months", "mixed": "Mixed"}
NOTE = ("Describes the last three months; it does not say what comes next. In our test (phase 10) contribution, its persistence and its speeding up told nothing about the next month that size, half-year momentum and "
        "three-month strength do not already tell.")


def kind(beyond: list[float]) -> str:
    """beyond: this month, the month before, the month before that."""
    a, b, c = (x > 0 for x in beyond)
    return "lasting" if a and b and c else "behind" if not (a or b or c) else "new" if a and not b and not c else "fading" if b and c and not a else "mixed"


def table(close: pd.DataFrame, weight: pd.Series) -> dict:
    """close: split-adjusted, sessions x stocks, at least 64 rows. weight: today's share of the fund. The weights of then are worked back from the prices."""
    c = close[[t for t in weight.index if t in close]].iloc[-SPAN - 1:]
    c = c.loc[:, c.notna().all()]
    w = weight.reindex(c.columns)
    w = w / w.sum()
    at = lambda b: c.iloc[-1 - b]
    back = lambda b: (lambda u: u / u.sum())(w * at(b) / at(0))
    beyond, given = [], []
    for a, b in ((0, MONTH), (MONTH, 2 * MONTH), (2 * MONTH, SPAN)):
        r, u = at(a) / at(b) - 1, back(b)
        idx = float((u * r).sum())
        beyond.append(u * (r - idx)); given.append(u * r)
    r, u = at(0) / at(SPAN) - 1, back(SPAN)
    idx = float((u * r).sum())
    x = pd.DataFrame({"weight": w, "ret": r, "contribution": u * r, "fair": u * idx, "beyond": u * (r - idx), "ahead": r - idx})
    x["months"] = list(np.column_stack([b.to_numpy() for b in beyond]).round(6).tolist())
    x["kind"] = [kind(m) for m in x["months"]]
    top = lambda s: float(s.nlargest(10).sum())
    return {"rows": x, "ret": idx, "top_share": top(w), "top_share_then": top(u), "left_out": int(len(weight) - len(c.columns))}


def page(t: dict, names: dict, as_of: str, since: str, top: int = 20) -> dict:
    """The largest helpers and the heaviest weights on the index, by what they did beyond their size, and the new and fading leaders."""
    x = t["rows"]
    by_size = x["contribution"].rank().corr(x["weight"].rank())
    keep = pd.Index([*x.nlargest(top, "beyond").index, *x.nsmallest(top, "beyond").index, *x[x["kind"] == "new"].nlargest(top, "beyond").index, *x[x["kind"] == "fading"].nlargest(top, "weight").index]).drop_duplicates()
    rows = [{"ticker": k, "name": names.get(k, k), **{c: round(float(r[c]), 6) for c in ("weight", "ret", "contribution", "fair", "beyond", "ahead")}, "months": r["months"], "kind": r["kind"]} for k, r in x.loc[keep].iterrows()]
    five = x.nlargest(5, "contribution")
    words = [f"The index made {t['ret']:+.1%}; the ten heaviest stocks are {t['top_share']:.0%} of it, {t['top_share_then']:.0%} three months ago.",
             f"Of its five largest contributors, {int((five['ahead'] > 0).sum())} beat the index{"." if (five["ahead"] > 0).all() else "; the others are there because they are large."}",
             f"{int((x['ahead'] > 0).sum())} of {len(x)} stocks did better than the index."]
    return {"as_of": as_of, "from": since, "ret": round(t["ret"], 5), "rows": rows, "kinds": KINDS, "counts": {k: int(v) for k, v in x["kind"].value_counts().items()}, "top_share": round(t["top_share"], 4), "top_share_then": round(t["top_share_then"], 4), "size_rank_link": None if np.isnan(by_size) else round(float(by_size), 2), "left_out": t["left_out"], "words": words, "note": NOTE}

"""Which strategies the data can judge, and since when. A rule tested on living companies only looks better than it was, so it gets no verdict where the dead ones are missing."""
from __future__ import annotations

import numpy as np
import pandas as pd

PERIODS = (("2003 to 2007", "2003", "2007"), ("2008 to 2013", "2008", "2013"), ("2014 to 2017", "2014", "2017"), ("2018 to 2020", "2018", "2020"), ("2021 to now", "2021", "2099"))
INPUTS = {"industry": "Industry", "statements": "Company statements", "earnings": "Earnings dates and estimates", "short interest": "Short interest", "insiders": "Insider purchases", "news": "News tone"}
NEEDS = {14: (), 20: (), 22: ("industry",), 25: (), 26: ("earnings",), 27: (), 28: ("earnings",), 35: ("statements",), 36: ("statements",), 37: ("statements",), 38: ("statements",), 44: ("earnings",), 63: ("insiders",), 64: ("statements",),
         65: ("short interest",), 66: (), 69: ("earnings",), 71: ("news",), 73: (), 78: ("earnings",), 95: ("industry",), 103: ("earnings", "industry"),
         23: (), 33: ("industry",), 76: ("news",), 18: (), 21: (), 29: (), 74: ("earnings",)}
FULL, SOME = 0.90, 0.75                                # share of all days on which a stock could be traded that has the data: enough, and enough with a warning
DEAD = 0.50                                            # and at least this share for companies that no longer trade


def tables(D) -> dict[str, np.ndarray]:
    """Per input, dates x stocks: was it known that day?"""
    industry = np.array([isinstance(x, str) and x not in ("", "Unknown") for x in D.ind])
    has = lambda f, col, first: _known(D, f, col, first)
    return {"industry": np.tile(industry, (len(D.I), 1)),
            "statements": np.isfinite(D.fund("t_revenue").to_numpy(float)) | np.isfinite(D.fund("t_net_income").to_numpy(float)), "earnings": D.recent(130).to_numpy(bool),
            "short interest": has("flow/short_interest.parquet", "available_from", "2018-01-11"), "insiders": has("insider.parquet", "filing_date", "2010-01-01"), "news": has("sentiment.parquet", "date", "2021-01-01")}


def _known(D, file: str, col: str, first: str) -> np.ndarray:
    """A stock counts as covered from the source's first year on if the source has any row for it."""
    names = set(D.read(file, columns=["ticker"])["ticker"].unique())
    return (np.array(D.I) >= first)[:, None] & np.array([t in names for t in D.cols])[None, :]


def report(D) -> list[dict]:
    """One row a strategy and period: how much of what could be traded had every input the rule needs."""
    ok, know = D.ok.to_numpy(bool), tables(D)
    gone, I, out = np.array([t.endswith("~") for t in D.cols]), np.array(D.I), []
    for n, needs in sorted(NEEDS.items()):
        have = ok.copy()
        for k in needs:
            have &= know[k]
        for name, a, b in PERIODS:
            t = (I >= a) & (I < f"{int(b) + 1}")
            alls, dead = ok[t].sum(), ok[t][:, gone].sum()
            if not alls:
                continue
            x, y = have[t].sum() / alls, have[t][:, gone].sum() / dead if dead else np.nan
            out.append({"n": n, "period": name, "needs": list(needs), "all": round(float(x), 3), "dead": None if np.isnan(y) else round(float(y), 3), "use": use(x, y)})
    return out


def use(share: float, dead: float) -> str:
    """yes, with care, or no."""
    if share < SOME or (dead == dead and dead < DEAD):
        return "no"
    return "yes" if share >= FULL else "with care"


def since(rows: list[dict], n: int, first: str = "2014") -> str | None:
    """The first year from which every later period is good enough for this strategy, not before `first`. None: no period is, so the strategy gets no verdict."""
    start = None
    for name, a, _ in reversed(PERIODS):
        if [r["use"] for r in rows if r["n"] == n and r["period"] == name] in (["yes"], ["with care"]) and a >= first:
            start = a
        else:
            break
    return start

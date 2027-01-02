"""The state of the market in eight words, from five votes, swings and breadth; `unclear` when the signs disagree. Everything is known at the close."""
from __future__ import annotations

import numpy as np
import pandas as pd

STATES = ("unclear", "strong bullish", "weak bullish", "range", "rolling over", "recovery", "weak bearish", "strong bearish", "stress")
UNCLEAR, STRONG_BULL, WEAK_BULL, RANGE, ROLLING, RECOVERY, WEAK_BEAR, STRONG_BEAR, STRESS = range(9)
BULL, BEAR = (STRONG_BULL, WEAK_BULL), (WEAK_BEAR, STRONG_BEAR)
VOTES = {"above_200": "The S&P 500 is above its 200-day average", "rising_50": "Its 50-day average is higher than 21 sessions ago", "up_63": "It is up over 63 sessions", "broad_200": "Half of all stocks or more are above their 200-day average", "broad_50": "Half or more are above their 50-day average"}
CONFIRM = 5
WORDS = {"strong bullish": "All five signs point up", "weak bullish": "Most signs point up", "range": "Goes nowhere", "rolling over": "Still above its long average, but most stocks are falling away", "recovery": "Still below its long average, but most stocks are turning up", "weak bearish": "Most signs point down",
         "strong bearish": "All five signs point down", "stress": "Swings are unusually large", "unclear": "The signs disagree"}


def table(spy: pd.Series, broad_50: pd.Series, broad_200: pd.Series) -> pd.DataFrame:
    """One row a session: the facts, the votes, state (code), sure (share of votes on its side; NaN where the state is not about direction), days (sessions in this state), confirmed (code of the last state that lasted CONFIRM sessions), forming.
    spy: closes; broad: shares of stocks above their averages (opportunity/features.py m_above50, m_above200)."""
    r, s50 = spy.pct_change(fill_method=None), spy.rolling(50).mean()
    x = pd.DataFrame({"d_200": spy / spy.rolling(200).mean() - 1, "slope_50": s50 / s50.shift(21) - 1, "r_63": spy / spy.shift(63) - 1, "broad_200": broad_200, "broad_50": broad_50, "broad_was": broad_50.shift(21), "swing": r.rolling(21).std() * 252 ** .5,
                      "path": (spy / spy.shift(63) - 1).abs() / r.abs().rolling(63).sum()})
    x["swing_usual"] = x["swing"].rolling(252, min_periods=126).median()
    known = x.notna().all(axis=1)
    v = pd.DataFrame({"above_200": x["d_200"] > 0, "rising_50": x["slope_50"] > 0, "up_63": x["r_63"] > 0, "broad_200": x["broad_200"] >= .5, "broad_50": x["broad_50"] >= .5})
    n, up, turn = v.sum(axis=1), x["d_200"] > 0, x["broad_50"] - x["broad_was"]
    state = np.select([~known, (x["swing"] >= .30) | ((x["swing"] >= 2 * x["swing_usual"]) & (x["swing"] >= .20)), ~up & (x["broad_50"] >= .5) & (turn >= .25), up & (x["broad_50"] < .4) & (turn <= -.25),
                       (x["d_200"].abs() <= .04) & (x["r_63"].abs() <= .04) & (x["path"] <= .15), (n == 5) & (x["d_200"] >= .03), up & (n >= 3), (n == 0) & (x["d_200"] <= -.03), ~up & (n <= 2)],
                      [UNCLEAR, STRESS, RECOVERY, ROLLING, RANGE, STRONG_BULL, WEAK_BULL, STRONG_BEAR, WEAK_BEAR], UNCLEAR)
    run = pd.Series(state).groupby((pd.Series(state) != pd.Series(state).shift()).cumsum()).cumcount().to_numpy() + 1
    firm = pd.Series(np.where(run >= CONFIRM, state, np.nan)).ffill().fillna(UNCLEAR).astype(int).to_numpy()
    sure = np.where(np.isin(state, BULL), n / 5, np.where(np.isin(state, BEAR), 1 - n / 5, np.nan))
    return pd.concat([x, v.add_prefix("vote_")], axis=1).assign(votes=n, state=state, sure=sure, days=run, confirmed=firm, forming=run < CONFIRM)


def say(x: pd.Series) -> dict:
    """The last session for a page."""
    f = lambda k: None if not np.isfinite(x[k]) else round(float(x[k]), 4)
    s = STATES[int(x["state"])]
    return {"state": s, "words": WORDS[s], "sessions": int(x["days"]), "forming": bool(x["forming"]), "confirmed": STATES[int(x["confirmed"])], "sure": f("sure"), "votes": [{"what": w, "yes": bool(x[f"vote_{k}"])} for k, w in VOTES.items()], **{k: f(k) for k in ("d_200", "r_63", "broad_50", "broad_was", "broad_200", "swing", "swing_usual")}}

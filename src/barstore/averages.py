"""Moving-average setups, buys and their mirror shorts, as dates x tickers tables. The Screener shows the last row; the study
(scripts/run_moving_average_study.py) tests every row. Spec docs/superpowers/specs/2026-12-26-moving-averages-design.md."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.lab.trade_plans import atr

# id: (buy name, buy rule, short name, short rule); how to read it is shown on the page
WORDS = {
    "lined_up": ("All Averages Lined Up", "A clean uptrend: price above the 5-day, and every average above the next longer one, all the way to one year.",
                 "All Averages Lined Down", "A clean downtrend: price below the 5-day, and every average below the next longer one, all the way to one year."),
    "widest_gap": ("Widest Gap Up", "The strongest long trends: the 20-day average furthest above the 180-day, top tenth of stocks.",
                   "Widest Gap Down", "The weakest long trends: the 20-day average furthest below the 180-day, bottom tenth of stocks."),
    "dip": ("Dip to the 20-Day", "A pause in an uptrend: 20-day above 60-day above 180-day, and today's low touched the rising 20-day but the close held above it.",
            "Rally to the 20-Day", "A pause in a downtrend: 20-day below 60-day below 180-day, and today's high touched the falling 20-day but the close stayed below it."),
    "shakeout": ("Shakeout and Reclaim", "A dip that failed: in an uptrend, price closed under the rising 60-day within the last week and closed back above it today.",
                 "Failed Breakout", "A rally that failed: in a downtrend, price closed over the falling 60-day within the last week and closed back below it today."),
    "early_turn": ("Early Turn Up", "A downtrend a month ago, now turning: 5-day above 10-day above a rising 20-day, and price moved above the 60-day in the last 3 sessions.",
                   "Early Turn Down", "An uptrend a month ago, now turning: 5-day below 10-day below a falling 20-day, and price moved below the 60-day in the last 3 sessions."),
    "big_cross": ("Big Cross Up", "The slow confirmation of a turn: the 60-day average crossed above the 180-day in the last 5 sessions.",
                  "Big Cross Down", "The slow confirmation of a turn: the 60-day average crossed below the 180-day in the last 5 sessions."),
    "snap_back": ("Snap-Back Up", "Stretched too far down in an uptrend: 2.5 or more average daily ranges under the 20-day, still above the 180-day.",
                  "Snap-Back Down", "Stretched too far up in a downtrend: 2.5 or more average daily ranges over the 20-day, still below the 180-day."),
    "coiled": ("Coiled, Breaking Out", "Quiet, then a move: the averages from 5 to 90 days sat within 4% of each other a week ago, and today is a 20-session closing high above all eight.",
               "Coiled, Breaking Down", "Quiet, then a move: the averages from 5 to 90 days sat within 4% of each other a week ago, and today is a 20-session closing low below all eight."),
}
COLUMNS = [f"a{n}" for n in (5, 10, 20, 30, 60, 90, 180, 252)]

# reversals first, as the page lists them
ORDER = ("snap_back", "shakeout", "early_turn", "big_cross", "dip", "coiled", "lined_up", "widest_gap")
# from data/lab/runs/2026-12-24_moving_averages_setups.json, the time exit
TESTED = {
    "ma_snap_back_buy": "held 10 sessions, the average trade made 0.8%, 55% gained, +0.2 points against the S&P 500 (16,188 trades). The best of the 16, but it could still be luck.",
    "ma_snap_back_short": "held 10 sessions, the average trade lost 0.1%, 48% gained, +0.5 points against the S&P 500 (12,087 trades). Did not pass.",
    "ma_shakeout_buy": "held 10 sessions, the average trade made 0.4%, 54% gained, -0.1 points against the S&P 500 (26,047 trades). Did not pass.",
    "ma_shakeout_short": "held 10 sessions, the average trade lost 0.6%, 46% gained, level with the S&P 500 (15,093 trades). Did not pass.",
    "ma_early_turn_buy": "held 10 sessions, the average trade made 0.6%, 53% gained, -0.1 points against the S&P 500 (14,770 trades). Did not pass.",
    "ma_early_turn_short": "held 10 sessions, the average trade lost 0.5%, 46% gained, level with the S&P 500 (25,435 trades). Did not pass.",
    "ma_big_cross_buy": "held 10 sessions, the average trade made 0.2%, 52% gained, -0.2 points against the S&P 500 (13,036 trades). Did not pass.",
    "ma_big_cross_short": "held 10 sessions, the average trade lost 0.9%, 44% gained, -0.1 points against the S&P 500 (13,784 trades). Did not pass.",
    "ma_dip_buy": "held 10 sessions, the average trade made 0.4%, 53% gained, level with the S&P 500 (64,306 trades). Did not pass.",
    "ma_dip_short": "held 10 sessions, the average trade lost 0.7%, 46% gained, level with the S&P 500 (32,437 trades). Did not pass.",
    "ma_coiled_buy": "held 10 sessions, the average trade made 0.3%, 54% gained, level with the S&P 500 (31,077 trades). Did not pass.",
    "ma_coiled_short": "held 10 sessions, the average trade lost 0.2%, 46% gained, +0.3 points against the S&P 500 (16,788 trades). Did not pass.",
    "ma_lined_up_buy": "held 10 sessions, the average trade made 0.2%, 52% gained, -0.1 points against the S&P 500 (59,222 trades). Did not pass.",
    "ma_lined_up_short": "held 10 sessions, the average trade lost 1.1%, 45% gained, -0.4 points against the S&P 500 (17,244 trades). Did not pass.",
    "ma_widest_gap_buy": "held 10 sessions, the average trade made 0.6%, 52% gained, +0.1 points against the S&P 500 (47,666 trades). Did not pass.",
    "ma_widest_gap_short": "held 10 sessions, the average trade lost 0.4%, 49% gained, +0.1 points against the S&P 500 (47,281 trades). Did not pass.",
}

LENGTHS = (5, 10, 20, 30, 60, 90, 180, 252)
RISING, TIGHT, STRETCH, TOP = 5, 0.04, 2.5, 0.90


def averages(close: pd.DataFrame) -> dict[int, pd.DataFrame]:
    return {n: close.rolling(n, min_periods=n).mean() for n in LENGTHS}


def recent(x: pd.DataFrame, n: int) -> pd.DataFrame:
    """True where x held on any of the last n sessions, today included."""
    return x.astype("float32").rolling(n, min_periods=1).max() > 0


def straight(x: pd.DataFrame, n: int) -> pd.DataFrame:
    """True where x held on each of the last n sessions, today included."""
    return x.astype("float32").rolling(n, min_periods=n).min() > 0


def setups(w: dict, ok: pd.DataFrame) -> dict[tuple[str, int], pd.DataFrame]:
    c, m = w["close"], averages(w["close"])
    a, rank = atr(w), (m[20] / m[180]).where(ok).rank(axis=1, pct=True)
    six = np.stack([m[n].to_numpy() for n in LENGTHS[:6]])
    tight = pd.DataFrame((six.max(axis=0) - six.min(axis=0)) / c.to_numpy(), index=c.index, columns=c.columns).shift(RISING) <= TIGHT
    out = {}
    for s in (1, -1):
        def over(x, y, s=s):
            return (x > y) if s > 0 else (x < y)

        def turning(n):
            return over(m[n], m[n].shift(RISING))
        reach, edge = (w["low"], c.rolling(20, min_periods=20).max()) if s > 0 else (w["high"], c.rolling(20, min_periods=20).min())
        lined = over(c, m[5])
        for x, y in zip(LENGTHS, LENGTHS[1:]):
            lined &= over(m[x], m[y])
        beyond = over(c, m[5])
        for n in LENGTHS[1:]:
            beyond &= over(c, m[n])
        crossed = over(m[60], m[180]) & ~over(m[60], m[180]).shift(1, fill_value=False) & m[180].shift(1).notna()
        above60 = over(c, m[60])
        fresh = above60 & ~above60.shift(1, fill_value=False) & m[60].shift(1).notna()
        out |= {("lined_up", s): lined,
                ("widest_gap", s): (rank >= TOP) if s > 0 else (rank <= 1 - TOP),
                ("dip", s): over(m[20], m[60]) & over(m[60], m[180]) & turning(20) & ~over(reach, m[20]) & over(c, m[20]),
                ("shakeout", s): over(m[60], m[180]) & turning(60) & fresh & recent(above60.shift(1, fill_value=False), 5),
                ("early_turn", s): over(m[60], m[20]).shift(20, fill_value=False) & over(m[180], m[60]).shift(20, fill_value=False) & over(m[5], m[10]) & over(m[10], m[20]) & turning(20) & above60 & recent(fresh, 3),
                ("big_cross", s): over(m[60], m[180]) & recent(crossed, 5),
                ("snap_back", s): over(m[60], m[180]) & over(c, m[180]) & (s * (m[20] - c) >= STRETCH * a),
                ("coiled", s): tight & beyond & (c == edge)}
    return {k: v & ok for k, v in out.items()}


def turns(w: dict, ok: pd.DataFrame) -> dict[tuple[str, int], pd.DataFrame]:
    """For each length: the price crossing it after a long spell on the other side, and holding it when tested."""
    c, m, out = w["close"], averages(w["close"]), {}
    for n, a in m.items():
        for s in (1, -1):
            beyond, behind = ((c > a), (c < a)) if s > 0 else ((c < a), (c > a))
            touch = (w["low"] <= a) if s > 0 else (w["high"] >= a)
            moving = (a > a.shift(RISING)) if s > 0 else (a < a.shift(RISING))
            out[f"cross {n}", s] = beyond & straight(behind.shift(1, fill_value=False), 20) & ok
            out[f"bounce {n}", s] = beyond & touch & moving & straight(beyond.shift(1, fill_value=False), 10) & ok
    return out


def latest(w: dict) -> tuple[pd.DataFrame, dict[tuple[str, int], pd.Series]]:
    """(how far each stock is from its eight averages plus `gap`, 20-day against 180-day; today's stocks for each setup)."""
    from barstore.lab.trade_plans import eligible
    m = {n: a.iloc[-1] for n, a in averages(w["close"]).items()}
    x = pd.DataFrame({f"a{n}": w["close"].iloc[-1] / a - 1 for n, a in m.items()} | {"gap": m[20] / m[180] - 1})
    return x, {k: v.iloc[-1] for k, v in setups(w, eligible(w)).items()}

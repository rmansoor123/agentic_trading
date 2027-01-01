"""The opportunities a wave stage can offer, how each would be traded, and the five separate scores. Rules fixed on 2026-12-31 before any result was seen.

An opportunity is the first session of a stage. Both sides, all four categories:
  before    formation of a rise (buy) or fall (short): an order at the level, good for `wait` sessions
  breakout  ignition: bought or sold short at the next open
  trend     expansion: next open
  failed    a breakout that failed: the other way, next open
  ending    a wave that decays: the other way, next open
  resume    a wave that decays: with the wave, next open. Added after the first results, because betting on the end lost on both sides in both periods; so its record there was seen before the rule.
            It was then tried once on the kept-back years 2003 to 2013 (docs/PHASE_3_REPORT.md) and was not confirmed
Maturity is never an entry: late in a wave the way back is long.
Plan. One unit is the stock's usual swing over the fast window F. Wrong if: one unit back through the level (before, breakout), or one unit against the signal's close (the others).
  Exits compared: at the end of the holding time only; with the stop; with the stop and a target of two or three times the risk. The stop alone is the main plan: a wave needs room to run; for resume, which was found without one, the holding time alone.
Scores, each 0 to 100 and never mixed into one another:
  potential  place of the day for the chance of a move twice as large as the stock's usual one over the holding time, either way (weights learned on 2014 to 2020)
  direction  place of the day for the side of that move (same years); mirrored for shorts
  readiness  how close the price is to the entry: 100 at the level, 0 one unit away; before a breakout times the share of formation signs seen
  alignment  market, sector and industry on the side of the trade: the average of S&P 500 against its 200-day average, share of stocks above the 50-day average, sector and industry places over 63 days
  risk       higher is worse: the average place of daily swings, assumed cost, the largest daily move against the trade in a month, and closeness of the next report
Rank: the plain average of potential, direction, readiness, alignment and (100 - risk). Equal weights, so nothing was fitted."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.intel import lifecycle as W

TYPES = {"before": ("Before the breakout", W.FORMATION, 1), "breakout": ("Breakout", W.IGNITION, 1), "trend": ("Trend continuing", W.EXPANSION, 1), "failed": ("Failed breakout", W.FAILED, -1), "ending": ("Wave ending", W.DECAY, -1), "resume": ("Wave resuming", W.DECAY, 1)}
HOLD = {"micro": 5, "short": 21, "medium": 63, "long": 126}
WAIT = {"micro": 3, "short": 5, "medium": 10, "long": 10}
PERSONA = {"micro": "momentum", "short": "swing", "medium": "position", "long": "investor"}            # who holds that long; failed breakouts and reports belong to the event trader as well
EXITS = {"time": (False, None), "stop": (True, None), "two": (True, 2.0), "three": (True, 3.0)}
MAIN = {"resume": "time"}                                # the exit a setup is judged by; "stop" for all others
SCORES = ("potential", "direction", "readiness", "alignment", "risk")
NEEDS = ("vol_21", "cost", "min_21", "max_21", "e_age", "m_spy_200", "m_above50", "s_63", "i_63")


def side_of(kind: str, wave: int) -> int:
    return wave * TYPES[kind][2]


def starts(stage: np.ndarray, code: int) -> np.ndarray:
    """The first session of each stretch in a stage."""
    on = stage == code
    return on & ~np.vstack([np.zeros((1, on.shape[1]), bool), on[:-1]])


def unit(sd, fast: int):
    return sd * fast ** 0.5


def stops(kind: str, wave: int, close, level, sd, fast: int):
    """The price at which the idea is wrong."""
    side, ref = side_of(kind, wave), level if kind in ("before", "breakout") else close
    return ref * (1 - side * unit(sd, fast))


def readiness(kind: str, side: int, close, level, sd, fast: int, points) -> np.ndarray:
    """100 at the level, 0 one unit away from it on either side."""
    away = np.abs(np.asarray(close) / np.asarray(level) - 1) / np.asarray(unit(sd, fast))
    near = 100 * (1 - np.clip(away, 0, 1))
    return near * np.asarray(points) / 3 if kind == "before" else near


def places(day: pd.DataFrame, weights: dict) -> pd.DataFrame:
    """One row a stock of one day (or many days, with a column date): places of the day for potential and lean, and the pieces of alignment and risk."""
    g = day.groupby("date")
    X = (g[weights["used"]].rank(pct=True) - 0.5).fillna(0.0).to_numpy("float32")
    out = pd.DataFrame(index=day.index)
    rank = lambda s: pd.Series(s, day.index).groupby(day["date"]).rank(pct=True)
    for h in weights["horizons"]:
        out[f"potential_{h}"] = 100 * rank(X @ np.array(weights["horizons"][h]["potential"], "float32"))
        out[f"lean_{h}"] = 100 * rank(X @ np.array(weights["horizons"][h]["direction"], "float32"))
    up = [100.0 * day["m_spy_200"].gt(0), 100 * day["m_above50"], 100 * g["s_63"].rank(pct=True), 100 * g["i_63"].rank(pct=True)]
    out["tide"] = pd.concat(up, axis=1).mean(axis=1)
    soon = (day["e_age"].clip(0, 63) / 63 * 100).fillna(50)                                   # reports come about every 63 sessions
    base = [100 * g["vol_21"].rank(pct=True), 100 * g["cost"].rank(pct=True), soon]
    out["risk_buy"] = pd.concat([*base, 100 * (-day["min_21"]).groupby(day["date"]).rank(pct=True)], axis=1).mean(axis=1)
    out["risk_short"] = pd.concat([*base, 100 * g["max_21"].rank(pct=True)], axis=1).mean(axis=1)
    return out


def scores(p: pd.DataFrame, side: int, hold: int, ready: np.ndarray) -> pd.DataFrame:
    way = lambda x: x if side > 0 else 100 - x
    out = pd.DataFrame({"potential": p[f"potential_{hold}"], "direction": way(p[f"lean_{hold}"]), "readiness": np.asarray(ready, float), "alignment": way(p["tide"]), "risk": p["risk_buy" if side > 0 else "risk_short"]}, p.index)
    out["rank"] = rank(out)
    return out


def rank(s: pd.DataFrame, without: str | None = None) -> pd.Series:
    """Unknown as soon as one score is unknown: an average of the others would be another rank."""
    x = s[list(SCORES)].assign(risk=100 - s["risk"])
    return (x.drop(columns=without) if without else x).mean(axis=1, skipna=False)

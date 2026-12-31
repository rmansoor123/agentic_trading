"""Waves, as the user defines them (docs/research/2026-12-30-user-wave-notes.md): a sustained move that is large against the stock's own normal behaviour and the market.
Abnormal move = the stock's daily returns less beta x SPY, summed. Significance = abnormal move / (its daily spread before the wave x sqrt(length)). In each category the wave is the look-back
with the largest significance, which gives its start, length and size together. It counts when significance is 2 or more, the stock itself moved that way, and the path was at least 1.5 times as
direct as a random walk. Tested in docs/research/code/wave_states.py: a wave alone does not say what comes next, so stages describe and the odds show how wide the outcomes are."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

BANDS = {"short": (5, 7, 10), "swing": (13, 16, 20), "medium": (27, 35, 45, 60), "long": (80, 110, 150, 200, 250), "structural": (400, 500, 750)}
SIGNIFICANT, DIRECT = 2.0, 1.5
HISTORY = 1150                                            # sessions needed for the longest look-back and the year before it
STAGES = ("Pullback", "Accelerating", "Emerging", "Expanding", "Next wave", "Igniting", "Forming", "Tiring", "Preparing", "Resting", "Ended")


def _was(a: np.ndarray, d: int) -> np.ndarray:
    """True where `a` held on any of the d sessions before."""
    n = np.vstack([np.zeros((1, a.shape[1]), "i4"), np.cumsum(a, 0, dtype="i4")])
    i = np.arange(len(a))
    return (n[i] - n[np.maximum(i - d, 0)]) > 0


def _lag(a: np.ndarray, d: int) -> np.ndarray:
    out = np.zeros_like(a)
    out[d:] = a[:-d]
    return out


def measure(close: pd.DataFrame, spy: pd.Series, bands=tuple(BANDS)) -> dict:
    """{band: {z, length, eff, wave (-1, 0, 1)}} for every day and stock, plus "sd": the current daily spread around the expected move, and "abn": running abnormal return per band."""
    r, mk = close.pct_change(fill_method=None), spy.pct_change(fill_method=None)
    r = r.where(r.abs() < 1.5)
    cov = r.mul(mk, axis=0).rolling(252, min_periods=200).mean() - r.rolling(252, min_periods=200).mean().mul(mk.rolling(252).mean(), axis=0)
    beta = cov.div(mk.rolling(252).var(), axis=0).clip(-1, 4)
    sd = r.sub(beta.shift(1).mul(mk, axis=0)).rolling(126, min_periods=100).std()
    sd = sd.where(sd > 5e-4)                              # a fund or stock that copies SPY exactly has no movement of its own
    x = r.fillna(0)
    run, path, market = x.cumsum(), x.abs().cumsum(), mk.fillna(0).cumsum()
    out = {"sd": sd, "run": run}
    for k in bands:
        z, n, e, ab = (np.zeros(close.shape, t) for t in ("f4", "i2", "f4", "f4"))
        good = np.zeros(close.shape, bool)
        for L in BANDS[k]:
            if L >= len(close):
                continue
            move = run - run.shift(L)
            a = (move - beta.shift(L).mul(market - market.shift(L), axis=0)).to_numpy()
            zz, ef = a / (sd.shift(L).to_numpy() * L ** 0.5), (move.abs() / (path - path.shift(L))).to_numpy()
            better = np.nan_to_num(np.abs(zz)) > np.abs(z)
            same = np.sign(zz) == np.sign((close / close.shift(L) - 1).to_numpy())
            for old, new in ((z, zz), (e, ef), (ab, a)):
                old[better] = new[better]
            n[better], good[better] = L, (same & (ef >= DIRECT / L ** 0.5))[better]
        out[k] = {"z": z, "length": n, "eff": e, "abnormal": ab, "wave": np.where(good & (np.abs(z) >= SIGNIFICANT), np.sign(z), 0).astype("i1")}
    return out


def stages(m: dict, close: pd.DataFrame, volume: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """(direction -1/0/1, stage index into STAGES or -1) for every day and stock. The medium wave sets the direction, then the long one, then the swing and short ones."""
    w, run = {k: m[k]["wave"] for k in ("short", "swing", "medium", "long")}, m["run"]
    r = close.pct_change(fill_method=None)
    quiet = ((r.rolling(20).std() / r.rolling(126).std()) <= 0.7).to_numpy()
    heavy = (volume.rolling(5).mean() / volume.rolling(60).mean() >= 1.5).to_numpy()
    fast, slow, month = (run - run.shift(10)).to_numpy(), ((run.shift(10) - run.shift(40)) / 3).to_numpy(), (run - run.shift(20)).to_numpy()
    edge = {1: (close >= close.rolling(60).max() * 0.97).to_numpy(), -1: (close <= close.rolling(60).min() * 1.03).to_numpy()}
    way, stage = np.zeros(close.shape, "i1"), np.full(close.shape, -1, "i1")
    lead = np.where(w["medium"] != 0, w["medium"], np.where(w["long"] != 0, w["long"], np.where(w["swing"] != 0, w["swing"], w["short"])))
    for s in (1, -1):
        sh, sw, me, lo = (w[k] == s for k in ("short", "swing", "medium", "long"))
        older = me & _was(me & _lag(me, 10), 60)
        gone = (_was(me | lo, 20)) & (lead == 0)
        rule = {"Pullback": lo & ~me & (w["short"] == -s), "Accelerating": me & (s * fast >= 2 * s * slow) & (s * slow > 0), "Emerging": me & ~older, "Expanding": older,
                "Next wave": sh & ~me & ~lo & _was(me, 60) & ~_was(sh, 10), "Igniting": sh & ~me & ~lo & ~_was(sh, 20) & heavy, "Forming": (sh | sw) & ~me & ~lo,
                "Tiring": lo & ~me & (s * month < 0), "Preparing": lo & ~me & quiet & edge[s], "Resting": lo & ~me, "Ended": gone}
        for i, k in enumerate(STAGES):
            hit = rule[k] & (stage == -1) & ((lead == s) | (k == "Ended"))
            stage[hit], way[hit] = i, s
    return way, stage


def driver(abnormal: float, on_reports: float, by_industry: float) -> str:
    """What carried most of the move, from two things that can be measured: the days that reacted to earnings, and the industry's own abnormal move over the same days."""
    if abnormal == 0:
        return "unclear"
    a, b = on_reports / abnormal, by_industry / abnormal
    if a >= 0.5 and a >= b:
        return "earnings"
    if b >= 0.5:
        return "industry"
    return "earnings and industry" if a >= 0.25 and b >= 0.25 else "its own story"


def odds_table() -> dict:
    return json.loads((Path(__file__).parent / "wave_odds.json").read_text())


def calm(sd, table: dict):
    """The daily spread to expect next: very wild and very quiet stocks both move back towards the middle, by a power measured on past outcomes."""
    return table["typical"] * (sd / table["typical"]) ** table["power"]


def odds(table: dict, sd: float) -> dict | None:
    """The range of past outcomes scaled to this stock's own daily swings. Splitting by stage or direction was tried and did not make it more accurate."""
    row, hold = table["rows"]["0|All"], table["hold"]
    if not np.isfinite(sd) or sd <= 0:
        return None
    k = calm(sd, table) * hold ** 0.5
    q = np.array(row["q"]) * k                             # quantiles at table["at"]
    at = np.array(table["at"])
    under = lambda x: float(np.interp(x, q, at))
    return {"low": round(float(np.interp(0.1, at, q)), 3), "mid": round(float(np.interp(0.5, at, q)), 3), "high": round(float(np.interp(0.9, at, q)), 3),
            "gain": round(1 - under(0.0), 2), "up20": round(1 - under(0.2), 2), "down10": round(under(-0.1), 2), "n": row["n"]}

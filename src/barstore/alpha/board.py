"""The opportunity board: fixed conditions that make a stock an opportunity of a kind, the same in the past and tonight, and the class of evidence behind it. Everything is known at the close. Nothing fills a list: no stock that fits, no row.
z holds one row a stock: features (opportunity/features.py), families of factors, wave stages (intel/lifecycle.py), engine columns (alpha/engines.py), and `large`, the place (0 to 1) of its chance of a large move."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.alpha import fusion as U
from barstore.alpha.engines import NAMES, STRONG
from barstore.intel import lifecycle as W

COVER, SOON, CASES = 0.60, 2, 100
WAVE = {5: "micro", 10: "micro", 21: "short", 42: "short", 63: "medium"}                       # the wave a holding time lives in
TYPES = {5: "short", 10: "short", 21: "medium", 42: "medium", 63: "extended"}
# key -> (name, holding times, why it might pay)
KINDS = {
    "emerging": ("Emerging wave", (10, 21, 63), "A wave is forming or has just broken out, and the stock is likelier than most to move far"),
    "momentum": ("High-quality momentum", (63,), "Among the strongest tenth over the year, and not only because its market or industry rose"),
    "trend": ("Trend continuing", (42,), "A wave under way in an industry that leads"),
    "breakout": ("Breakout", (10,), "Closed through its range on at least 1.5 times the usual volume"),
    "squeeze": ("Compression to expansion", (10,), "Was unusually quiet and now pushes out of its range on volume"),
    "catalyst": ("Catalyst", (10,), "A recent report or jump that prices may still be taking in"),
    "leader": ("Sector leader", (42,), "Leads a leading industry"),
    "turn": ("Strength turning", (21,), "Its strength against the market is changing direction"),
    "pullback": ("Pullback in a trend", (5,), "Strong for half a year, weak for a week"),
    "reversal": ("Potential reversal", (10,), "A breakout the other way has failed, or a long move the other way is losing strength"),
    "watch": ("Watchlist", (63,), "A longer wave may be forming, nothing has happened yet"),
}
NEEDS = ("r_5", "r_63", "r_126", "d_50", "v_1", "e_age", "gap_big")
LIFE = tuple(f"{c}_{u}_stage" for c in ("micro", "short", "medium") for u in ("up", "dn"))
OBSERVE, RESEARCH, PAPER, VALID, INVALID = "observation", "research", "paper", "validated", "invalidated"
CLASSES = {OBSERVE: "Observation", RESEARCH: "Research candidate", PAPER: "Paper-trading candidate", VALID: "Validated candidate", INVALID: "Invalidated"}
STATES = ("no wave", "formation", "ignition", "acceleration", "continuation", "deceleration", "exhaustion", "failure or reversal")


def place(x: pd.Series, day=None) -> np.ndarray:
    """Places of the day, -0.5 to 0.5, unknown in the middle."""
    g = pd.Series(np.asarray(x, float)).groupby(np.zeros(len(x), int) if day is None else np.asarray(day))
    return ((g.rank() - .5) / g.transform("count") - .5).fillna(0.0).to_numpy()


def kinds(z: pd.DataFrame, side: int, day=None) -> dict[str, dict[int, np.ndarray]]:
    """{kind: {holding time: which rows fit}} for one side."""
    s, u, o = side, "up" if side > 0 else "dn", "dn" if side > 0 else "up"
    d = {k: s * z[f"{k}_dir"].fillna(0.0).to_numpy() for k in NAMES}
    st = lambda c, w, *codes: np.isin(z[f"{c}_{w}_stage"].fillna(0).to_numpy(), codes)
    num = lambda c: z[c].to_numpy(float)
    half, week, quarter = (s * place(z[c], day) for c in ("r_126", "r_5", "r_63"))
    far = z["large"].to_numpy(float) >= .60
    fresh = np.fmin(np.where(np.isfinite(num("e_age")), num("e_age"), 999), np.where(np.isfinite(num("gap_big")), num("gap_big"), 999)) <= 21
    out = {
        "emerging": {h: st(WAVE[h], u, W.FORMATION, W.IGNITION) & far for h in KINDS["emerging"][1]},
        "momentum": {63: (s * place(z["momentum"], day) >= .40) & (s * num("residual") > 0)},
        "trend": {42: st("short", u, W.EXPANSION) & (s * num("d_50") > 0) & (d["leader"] >= STRONG)},
        "breakout": {10: st("micro", u, W.IGNITION) | (st("short", u, W.IGNITION) & (num("v_1") >= W.HEAVY))},
        "squeeze": {10: (d["squeeze"] >= STRONG) & (z["squeeze_move"].fillna(0.0).to_numpy() >= .20)},
        "catalyst": {10: (d["catalyst"] >= .40) & fresh},
        "leader": {42: d["leader"] >= .40},
        "turn": {21: (d["turn"] >= .40) & (s * z["turn_gain"].fillna(0.0).to_numpy() > 0)},
        "pullback": {5: (half >= STRONG) & (s * num("d_50") > 0) & (week <= -STRONG)},
        "reversal": {10: st("micro", o, W.FAILED) | st("short", o, W.FAILED) | ((quarter <= -STRONG) & (d["turn"] >= STRONG))},
    }
    some = np.zeros(len(z), bool)
    for v in out.values():
        for m in v.values():
            some |= m
    out["watch"] = {63: st("medium", u, W.FORMATION) & ~some}
    return out


def support(z: pd.DataFrame, side: int) -> tuple[np.ndarray, np.ndarray]:
    """(engines strong for this side, engines strong against it)."""
    up, dn = U.sides(z)
    return (up, dn) if side > 0 else (dn, up)


def candidate(z: pd.DataFrame, side: int) -> np.ndarray:
    """Research candidate: two engines or more for it, none against, enough facts known. A coming report is no part of it: in the past nobody knew the dates on which companies later did report (Phase 6.1)."""
    yes, no = support(z, side)
    return (yes >= 2) & (no == 0) & (U.coverage(z) >= COVER)


def paid(e: dict | None) -> bool:
    """Did comparable past opportunities, entered and managed by this very plan, make money after costs on average in both periods, 100 or more in each? e: {early, late: {n, net}} of one strategy (trade/rules.py strategy())."""
    return bool(e) and all((e.get(p) or {}).get("n", 0) >= CASES and e[p]["net"] is not None and e[p]["net"] > 0 for p in ("early", "late"))


def classify(fits: bool, near: bool, hard: bool, strategy: str, past: dict | None, forward: dict | None = None) -> str:
    """fits: candidate() without a doubtful price. strategy: the full name of what would be traded, category, side, time, plan and size. past: {strategy, early, late, proven}; forward: {strategy, passed}, whether its paper trades meet every line of trade/promote.py. Evidence of
    another strategy is no evidence: then it stays a research candidate."""
    if not fits:
        return OBSERVE
    if not near or hard or not past or past.get("strategy") != strategy or not paid(past):
        return RESEARCH
    f = forward if forward and forward.get("strategy") == strategy else {}
    return VALID if past.get("proven") and f.get("passed") is True and f.get("allowed") is True else PAPER


def state(stage: np.ndarray, far: np.ndarray, faster: np.ndarray) -> np.ndarray:
    """The seven states of a wave as numbers of STATES. far: 2.5 units or more from its average; faster: the fast window brought more than the one before it."""
    return np.select([np.isin(stage, (W.FAILED, W.DECAY)), stage == W.FORMATION, stage == W.IGNITION, (stage == W.EXPANSION) & faster, stage == W.EXPANSION, (stage == W.MATURITY) & far, stage == W.MATURITY], [7, 1, 2, 3, 4, 6, 5], 0).astype("int8")


def wave_states(D, b: dict, waves: dict) -> dict[str, dict[int, np.ndarray]]:
    """{category: {side: states, sessions x stocks}}. waves: {category: lifecycle.category()}."""
    out, own, sd = {}, b["own"], b["sd"]
    for c, x in waves.items():
        B, fast, _ = W.CATEGORIES[c]
        mean, now, was = D.c.rolling(B).mean(), own - own.shift(fast), own.shift(fast) - own.shift(2 * fast)
        out[c] = {s: state(x[s]["stage"], (s * (D.c / mean - 1) / (sd.shift(1) * B ** .5)).to_numpy() >= W.FAR, (s * (now - was)).to_numpy() > 0) for s in (1, -1)}
    return out


def near(z: pd.DataFrame, side: int, states: np.ndarray, swing) -> np.ndarray:
    """Close enough to enter: the wave is not exhausted, and the last day did not already run three usual daily swings on this side."""
    return (np.asarray(states) != STATES.index("exhaustion")) & ~(side * z["r_1"].to_numpy(float) > 3 * np.asarray(swing, float))

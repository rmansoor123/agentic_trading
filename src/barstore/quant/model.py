"""Two plain models and the way they are learned: year by year, on the past only. The brake is fixed (0.02, as in Phase 3 and 4), nothing is tuned."""
from __future__ import annotations

import numpy as np

BRAKE, STEP, FIRST = 0.02, 5, 2017


def ridge(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Weights, the constant last. The inputs are on a scale of places, so one brake fits all; the constant has none."""
    A = np.column_stack([X, np.ones(len(X), X.dtype)]).astype("float64")
    R = BRAKE * np.eye(A.shape[1])
    R[-1, -1] = 0
    return np.linalg.solve(A.T @ A / len(A) + R, A.T @ y / len(A))


def logit(X: np.ndarray, y: np.ndarray, rounds: int = 8) -> np.ndarray:
    """The same with a yes or no, by Newton's method."""
    A = np.column_stack([X, np.ones(len(X), X.dtype)]).astype("float64")
    R = BRAKE / 4 * np.eye(A.shape[1])                                # a quarter: the curve of a coin toss is a quarter of that of a square
    R[-1, -1] = 0
    w = np.zeros(A.shape[1])
    w[-1] = np.log(max(y.mean(), 1e-4) / max(1 - y.mean(), 1e-4))
    for _ in range(rounds):
        p = 1 / (1 + np.exp(-np.clip(A @ w, -30, 30)))
        step = np.linalg.solve((A * (p * (1 - p))[:, None]).T @ A / len(A) + R, A.T @ (y - p) / len(A) - R @ w)
        w += step
        if np.abs(step).max() < 1e-7:
            break
    return w


def say(X: np.ndarray, w: np.ndarray, chance: bool = False) -> np.ndarray:
    s = X.astype("float64") @ w[:-1] + w[-1]
    return 1 / (1 + np.exp(-np.clip(s, -30, 30))) if chance else s


def learnable(session: np.ndarray, start: int, hold: int) -> np.ndarray:
    """Rows a model used from session `start` on may learn from: every STEP-th session, and bought (session + 1) and sold (session + 1 + hold at the latest, one more for a sale at the next open) before `start`."""
    return (session % STEP == 0) & (session + hold + 2 <= start)


def forward(X: np.ndarray, y: np.ndarray, session: np.ndarray, years: np.ndarray, hold: int, chance: bool = False, first: int = FIRST, clip: bool = True) -> tuple[np.ndarray, dict]:
    """(what each year's model said, NaN before `first`; {year: weights, and "next": learned from everything known at the end, for the evenings to come}). y: NaN where the result is unknown. Numbers are cut at the 1st and 99th hundredth of what was learned from."""
    out, weights = np.full(len(y), np.nan, "float32"), {}
    for year in [*range(first, int(years.max()) + 1), "next"]:
        now = years == year if year != "next" else np.zeros(len(y), bool)
        if year != "next" and not now.any():
            continue
        m = learnable(session, int(session[now].min()) if now.any() else int(session.max()) + 1, hold) & np.isfinite(y)
        t = y[m].astype("float64")
        if clip and not chance:
            t = np.clip(t, *np.quantile(t, [.01, .99]))
        w = (logit if chance else ridge)(X[m], t)
        out[now], weights[year] = say(X[now], w, chance), w
    return out, weights

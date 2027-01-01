"""Four ways to put the engines together, from plain to learned (rules, part B). The learned ones must beat the plain average in both periods to be used."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.alpha.engines import NAMES, STRONG
from barstore.quant import factors as Q

WAYS = {"average": "Plain average of the four engines", "count": "Engines for minus engines against", "learned": "Learned: the engines, and the engines times the market's trend", "learned_all": "Learned: the engines with the 15 factors"}


def directions(z: pd.DataFrame) -> np.ndarray:
    """Places of the four engines, unknown as the middle."""
    return z[[f"{k}_dir" for k in NAMES]].fillna(0.0).to_numpy("float32")


def average(z: pd.DataFrame, without: str | None = None) -> np.ndarray:
    return directions(z)[:, [i for i, k in enumerate(NAMES) if k != without]].mean(axis=1)


def sides(z: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """(engines strong upwards, engines strong downwards) for each row."""
    d = directions(z)
    return (d >= STRONG).sum(axis=1), (d <= -STRONG).sum(axis=1)


def coverage(z: pd.DataFrame) -> np.ndarray:
    return z[[f"{k}_cover" for k in NAMES]].fillna(0.0).mean(axis=1).to_numpy()


def inputs(z: pd.DataFrame, way: str) -> np.ndarray:
    """What a learned way reads. z: engine columns, t_m_spy_200, and for learned_all the factor places."""
    d = directions(z)
    if way == "learned":
        return np.hstack([d, d * z[["t_m_spy_200"]].to_numpy("float32")])
    return np.hstack([z[list(Q.INPUTS)].fillna(0.0).to_numpy("float32"), d])


def names(way: str) -> list[str]:
    return [*NAMES, *[f"{k} x trend" for k in NAMES]] if way == "learned" else [*Q.INPUTS, *NAMES]

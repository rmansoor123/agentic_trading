"""How often, and by how much, an index beat a benchmark at every time scale."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

BAR = {"months_beat": 0.60, "years_beat": 0.75, "ir": 0.50, "pool_t": 2.0, "extra_drawdown": 0.05}


def by_period(r: pd.Series, freq: str) -> pd.Series:
    """Compound daily returns into days (D), weeks (W), months (M), quarters (Q) or years (Y)."""
    if freq == "D":
        return r
    key = pd.PeriodIndex(pd.to_datetime(r.index), freq={"W": "W-FRI"}.get(freq, freq))
    return (1.0 + r).groupby(key).prod() - 1.0


def drawdown(r: pd.Series) -> float:
    v = (1.0 + r).cumprod()
    return float((v / v.cummax().clip(lower=1.0) - 1.0).min())


def annual(r: pd.Series) -> float:
    return float((1.0 + r).prod() ** (252 / len(r)) - 1.0)


def against(r: pd.Series, bench: pd.Series) -> dict:
    d = pd.concat([r.rename("r"), bench.rename("b")], axis=1).dropna()
    out = {}
    for f, label in (("D", "days"), ("W", "weeks"), ("M", "months"), ("Q", "quarters"), ("Y", "years")):
        x = by_period(d["r"], f) - by_period(d["b"], f)
        out[f"{label}_beat"], out[f"{label}_n"] = float((x > 0).mean()), int(len(x))
    m = by_period(d["r"], "M") - by_period(d["b"], "M")
    y = by_period(d["r"], "Y") - by_period(d["b"], "Y")
    sd = float(m.std())
    out["ir"] = float(m.mean() / sd * math.sqrt(12)) if sd > 0 else float("nan")
    out["t"] = float(m.mean() / sd * math.sqrt(len(m))) if sd > 0 else float("nan")
    out["excess"] = annual(d["r"]) - annual(d["b"])
    out["worst_year"] = float(y.min())
    run = worst = 0
    for v in m:
        run = run + 1 if v <= 0 else 0
        worst = max(worst, run)
    out["longest_losing_months"] = worst
    return out


def scorecard(r: pd.Series, spy: pd.Series, oef: pd.Series, pool: pd.Series) -> dict:
    b = spy.reindex(r.index)
    out = {"annual": annual(r), "vol": float(r.std() * np.sqrt(252)), "drawdown": drawdown(r),
           "spy": against(r, spy), "oef": against(r, oef), "pool": against(r, pool),
           "spy_annual": annual(b.dropna()), "spy_drawdown": drawdown(b.dropna())}
    s = out["spy"]
    fails = [k for k in ("months_beat", "years_beat", "ir") if not s[k] >= BAR[k]]
    if not (out["oef"]["ir"] >= BAR["ir"]):
        fails.append("oef")
    if not out["pool"]["t"] >= BAR["pool_t"]:
        fails.append("pool")
    if out["drawdown"] < out["spy_drawdown"] - BAR["extra_drawdown"]:
        fails.append("drawdown")
    out["passed"], out["fails"] = not fails, fails
    return out

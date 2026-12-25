"""Do the parts of the conviction score pick better leads? Pre-registered 2026-12-24
(docs/superpowers/specs/2026-12-24-conviction-check-design.md)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.conviction import CALM_ATR, DATA_OF_FAMILY, EXTREME, FRESH_DAYS
from barstore.lab.increment import MIN_NAMES, side_score, top_n
from barstore.lab.legs import signal_ranks
from barstore.lab.registry import Signal
from barstore.lab.verdict import judge, pass_t

NAME_PARTS = ("strength", "data_kinds", "insider", "fresh_report", "report_ahead", "calm", "liquidity")
ORDERINGS = ("whole", "simple", "strength_order")       # upper vs lower half of the top 20
MIN_SIDE = 5


def report_within(panel: pd.DataFrame, earn: pd.DataFrame, sessions_ahead: int) -> pd.Series:
    """True when the ticker's next report falls inside the holding period (conviction.score's rule)."""
    days = pd.Timedelta(days=round(sessions_ahead * 7 / 5))
    keys = pd.DataFrame({"ticker": panel["ticker"].to_numpy(), "_d": pd.to_datetime(panel["date"]).to_numpy(),
                         "_i": np.arange(len(panel))}).sort_values("_d", kind="stable")
    ev = earn[["ticker", "report_date"]].dropna().drop_duplicates()
    ev = ev.assign(_d=pd.to_datetime(ev["report_date"]))
    ev = ev.assign(_next=ev["_d"])[["ticker", "_d", "_next"]].sort_values("_d", kind="stable")
    m = pd.merge_asof(keys, ev, on="_d", by="ticker", direction="forward", allow_exact_matches=False)
    hit = (m["_next"] - m["_d"] <= days).to_numpy()
    out = np.zeros(len(panel), dtype=bool)
    out[m["_i"].to_numpy()] = hit
    return pd.Series(out, index=panel.index)


def traits(panel: pd.DataFrame, signals: list[Signal], side: str, ahead: pd.Series) -> pd.DataFrame:
    """Per row, whether the score favours it on each name-level part (NaN: not applicable)."""
    kinds: dict[str, pd.Series] = {}
    for s in signals:
        p = signal_ranks(panel, s.column, s.orientation, MIN_NAMES)
        hit = (p if side == "long" else 1.0 - p) >= EXTREME
        k = DATA_OF_FAMILY.get(s.family, "price")
        kinds[k] = kinds[k] | hit if k in kinds else hit
    n_kinds = sum(h.astype(int) for h in kinds.values())
    sup = panel["eps_surprise"].astype("float64")
    good = sup > 0 if side == "long" else sup < 0
    t = pd.DataFrame(index=panel.index)
    t["data_kinds"] = (n_kinds >= 2).astype(float) if len(kinds) > 1 else np.nan
    ins = panel["insider_buyers_30"].astype("float64")
    t["insider"] = (ins >= 1).astype(float).where(ins.notna()) if side == "long" else np.nan
    t["fresh_report"] = (good & (panel["days_since_report"] <= FRESH_DAYS)).astype(float)
    t["report_ahead"] = (~ahead).astype(float)
    t["calm"] = (panel["atr_pct"] >= CALM_ATR).astype(float).where(panel["atr_pct"].notna())
    t["liquidity"] = (np.exp(panel["log_dollar_volume"].astype("float64")) >= 20e6).astype(float)
    t["n_kinds"] = n_kinds
    return t


def points(t: pd.DataFrame, score: pd.Series, dollar_volume: pd.Series) -> pd.Series:
    """The parts of conviction.score that differ between names on one list."""
    agree = ((t["n_kinds"] - 1).clip(lower=0) * 5).clip(upper=10) + 6 * t["insider"].fillna(0) \
        + 5 * t["fresh_report"]
    conflict = (5 * (1 - t["report_ahead"]) + 10 * (1 - t["calm"].fillna(1))).clip(upper=15)
    fit = np.select([dollar_volume >= 20e6, dollar_volume >= 5e6], [3, 1], 0)
    return score.clip(0, 1) * 25 + agree.clip(upper=20) - conflict + fit


def simple_points(t: pd.DataFrame, score: pd.Series) -> pd.Series:
    """The new short score's points that differ between names on one list
    (docs/superpowers/specs/2026-12-24-simple-score-design.md)."""
    return score.clip(0, 1) * 25 + 3 * (t["n_kinds"] >= 2)


def split_diff(ret: pd.Series, date: pd.Series, favoured: pd.Series) -> pd.Series:
    """Mean return of favoured minus other names per date, each with MIN_SIDE names or more."""
    ok = favoured.notna() & ret.notna()
    g = ret[ok].groupby([date[ok], favoured[ok] > 0.5]).agg(["mean", "size"])
    m = g["mean"].where(g["size"] >= MIN_SIDE).unstack().reindex(columns=[False, True])
    return (m[True] - m[False]).dropna().sort_index()


def list_series(panel: pd.DataFrame, signals: list[Signal], side: str, horizon: int,
                ahead: pd.Series) -> pd.DataFrame:
    """One list's daily series, per session held: the ORDERINGS, each name part, and `level` (the
    fifth's own signed return)."""
    score = side_score(panel, signals, side)
    fifth = score.groupby(panel["date"]).rank(pct=True) > 0.8
    picks = top_n(panel, score, panel["sector"])
    t = traits(panel, signals, side, ahead)
    t["strength"] = pd.Series(panel.index.isin(picks), index=panel.index).astype(float)
    sign = 1.0 if side == "long" else -1.0
    ret = sign * panel[f"w_fwd_{horizon}"].astype("float64") / horizon
    out = {p: split_diff(ret[fifth], panel.loc[fifth, "date"], t.loc[fifth, p]) for p in NAME_PARTS}
    d = panel.loc[picks, "date"]
    whole = points(t, score, np.exp(panel["log_dollar_volume"].astype("float64")))
    for name, pts in zip(ORDERINGS, (whole, simple_points(t, score), score)):
        r = pts.loc[picks].groupby(d)
        upper = r.rank(method="first") > r.transform("size") / 2
        out[name] = split_diff(ret.loc[picks], d, upper.astype(float))
    out["level"] = ret[fifth].groupby(panel.loc[fifth, "date"]).mean()
    return pd.DataFrame(out).sort_index()


def name_verdict(series: pd.Series, horizon: int, regime: pd.Series) -> dict:
    s = series.dropna()
    if len(s) < 250:
        return {"verdict": "not testable", "dates": len(s)}
    v, back = judge(s, horizon, regime), judge(-s, horizon, regime)
    return {"verdict": "supported" if v.passed else "backwards" if back.passed else "no evidence",
            "t": v.t, "bp_per_day": v.mean * 1e4, "positive_periods": v.positive_periods,
            "up_bp": v.up_mean * 1e4, "down_bp": v.down_mean * 1e4, "dates": v.n_dates, "reasons": v.reasons}


def day_type_verdict(level: pd.Series, favoured: pd.Series, horizon: int) -> dict:
    """Return on favoured days minus other days, with the t of that regression slope."""
    d = pd.DataFrame({"y": level, "x": favoured.reindex(level.index).astype("float64")}).dropna()
    x = d["x"] - d["x"].mean()
    beta = float((x * d["y"]).sum() / (x ** 2).sum())
    resid = d["y"] - d["y"].mean() - beta * x
    t = pass_t(beta + x * resid / (x ** 2).mean(), horizon)
    return {"verdict": "supported" if t >= 3 else "backwards" if t <= -3 else "no evidence", "t": t,
            "bp_per_day": beta * 1e4, "favoured_bp": float(d.loc[d.x > 0.5, "y"].mean() * 1e4),
            "other_bp": float(d.loc[d.x < 0.5, "y"].mean() * 1e4), "dates": len(d)}

"""Leads built from the signals the lab validated (spec section 3).

For each bucket and side, every ticker is scored from that bucket/side's live signals:
the oriented percentile of each signal (short side mirrored, so the most extreme name
scores 1.0 either way), averaged within its family, then across families. The family
step is the cap recorded in docs/DECISIONS.md (2026-12-06): four reversal windows are one
idea and must not outvote an earnings signal four to one. A ticker missing more than half
of the signals is skipped. The best names, under a per-sector cap, get ATR trade levels
from the bucket's bands, mirrored for shorts.
"""
from __future__ import annotations

import json
import logging

import numpy as np
import pandas as pd

from barstore import horizons as H
from barstore.leads import LEAD_COLUMNS, RiskBudget
from barstore.lab.live import LiveSignal
from barstore.lab.registry import BUCKET_HORIZONS

log = logging.getLogger(__name__)

LAB_LEAD_COLUMNS = LEAD_COLUMNS + ["side", "source", "lab_version", "hold_bars",
                                   "signals", "disagree"]


def score_side(today: pd.DataFrame, signals: list[LiveSignal], side: str,
               min_names: int = 20) -> pd.DataFrame:
    """Score each row of `today` (assumed one row per ticker).

    A signal with fewer than `min_names` values contributes NaN for every ticker, as in
    the lab; a signal whose column is absent is treated as all-NaN (and logged).
    """
    strengths, families, pct = {}, {}, {}
    for s in signals:
        if s.column in today.columns:
            v = s.orientation * today[s.column].astype("float64")
        else:
            log.warning("live signal %s: column %s missing from today's panel",
                        s.name, s.column)
            v = pd.Series(np.nan, index=today.index, dtype="float64")
        n = int(v.notna().sum())
        if n < min_names:
            v = pd.Series(np.nan, index=today.index, dtype="float64")
            n = 0
        p = v.rank(pct=True)
        pct[s.name] = p
        strengths[s.name] = p if side == "long" else (1.0 - p + 1.0 / n if n else p)
        families.setdefault(s.family, []).append(s.name)
    st = pd.DataFrame(strengths, index=today.index)
    fam = pd.DataFrame({f: st[names].mean(axis=1) for f, names in families.items()},
                       index=today.index)
    score = fam.mean(axis=1)
    missing = st.isna().sum(axis=1)
    score[missing > len(signals) / 2] = np.nan
    explain = [[{"signal": s.name, "family": s.family,
                 "percentile": round(float(pct[s.name].iloc[i]), 3)}
                for s in signals if pd.notna(pct[s.name].iloc[i])]
               for i in range(len(today))]
    return pd.DataFrame({"score": score, "explain": explain}, index=today.index)


# A short can make at most 100%; on a very volatile stock reward_mult x ATR can exceed
# the price, so the target is floored at a 90% decline.
SHORT_TARGET_FLOOR = 0.10


def trade_levels(close: float, atr: float, side: str, stop_mult: float,
                 reward_mult: float) -> tuple[float, float]:
    if side == "long":
        return close - stop_mult * atr, close + reward_mult * atr
    return close + stop_mult * atr, max(close - reward_mult * atr, SHORT_TARGET_FLOOR * close)


def _bands(bucket: int, levels: dict | None) -> tuple[float, float]:
    if levels and bucket in levels:
        return tuple(levels[bucket])
    sa = H.get(bucket).stop_atr
    return float(sa[0]), float(sa[1]) * 2.0


def build_lab_leads(today: pd.DataFrame, live: dict, as_of: str, lab_version: str,
                    budget: RiskBudget, top_n: int = 20,
                    levels: dict | None = None, min_names: int = 20,
                    source: str = "lab") -> pd.DataFrame:
    today = today.drop_duplicates("ticker", keep="last").reset_index(drop=True)
    rows = []
    for (bucket, side), signals in sorted(live.items()):
        if not signals:
            continue
        s = score_side(today, signals, side, min_names)
        cand = today.assign(score=s["score"], explain=s["explain"]).dropna(subset=["score"])
        cand = cand[(cand["atr_pct"] > 0) & (cand["close"] > 0)]
        cand = cand.sort_values("score", ascending=False).drop_duplicates("ticker")
        if budget.max_per_sector:
            cand = cand.groupby(cand["sector"].fillna("(none)"), group_keys=False,
                                sort=False).head(budget.max_per_sector)
            cand = cand.sort_values("score", ascending=False)
        cand = cand.head(top_n)
        horizon = H.get(bucket)
        stop_mult, reward_mult = _bands(bucket, levels)
        for r in cand.itertuples(index=False):
            close, atr = float(r.close), float(r.atr_pct) * float(r.close)
            stop, target = trade_levels(close, atr, side, stop_mult, reward_mult)
            shares, dollars, risk_dollars = budget.size(close, stop)
            risk, reward = abs(close - stop), abs(target - close)
            explain = r.explain
            rows.append({
                "as_of": as_of, "regime": None, "bucket": bucket,
                "bucket_name": horizon.name, "horizon_label": horizon.label,
                "ticker": r.ticker, "sector": r.sector, "setup": f"lab_{side}",
                "direction": side, "strength": float(r.score),
                "entry": close, "stop": stop, "target": target,
                "risk_per_share": risk, "reward_per_share": reward,
                "rr": reward / risk, "risk_atr": stop_mult, "reward_atr": reward / atr,
                "shares": shares, "position_dollars": dollars, "risk_dollars": risk_dollars,
                "risk_pct_of_equity": (risk_dollars / budget.equity)
                if (risk_dollars and budget.equity) else None,
                "atr_pct": float(r.atr_pct), "adr_pct": None,
                "dollar_volume": getattr(r, "dollar_volume", None),
                "market_cap": getattr(r, "market_cap", None),
                "rationale": "; ".join(
                    f"{e['signal']} "
                    f"{(e['percentile'] if side == 'long' else 1 - e['percentile']):.0%}"
                    for e in explain),
                "side": side, "source": source, "lab_version": lab_version,
                "hold_bars": BUCKET_HORIZONS[bucket][0],
                "signals": json.dumps(explain), "disagree": "[]",
            })
    out = pd.DataFrame(rows, columns=LAB_LEAD_COLUMNS)
    if out.empty:
        return out
    where: dict[str, list[tuple[int, str]]] = {}
    for t, b, sd in zip(out["ticker"], out["bucket"], out["side"]):
        where.setdefault(t, []).append((int(b), sd))
    out["disagree"] = [json.dumps([f"b{b} {s}" for b, s in where[t] if s != side])
                       for t, side in zip(out["ticker"], out["side"])]
    return out

"""The last session's big moves, why they happened, and what moves like them did next."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.news_reason import LABELS, reason  # noqa: F401 (used through this module)

MIN_MOVE, MIN_PRICE, MIN_DOLLAR_VOLUME = 0.10, 5.0, 5e6
LARGE_CAP, LARGE_MOVE = 10e9, 0.05          # a 5% day is already news for a $10B+ company
HOLDS = ("5", "21")
UNLIKELY_UP, UNLIKELY_DOWN = 2.0, -0.70   # with no story, more likely a bad price or a missed split


def big_moves(close: pd.DataFrame, raw: pd.DataFrame, dollar_volume: pd.DataFrame, cap: pd.Series) -> pd.DataFrame:
    """Largest first. Price and dollar volume are the day before's, as in the study."""
    ret = close.iloc[-1] / close.iloc[-2] - 1
    dv = dollar_volume.iloc[-21:-1].mean()
    cap = cap.reindex(ret.index).fillna(0)
    need = np.where(cap >= LARGE_CAP, LARGE_MOVE, MIN_MOVE)
    ok = (raw.iloc[-2] >= MIN_PRICE) & (dv >= MIN_DOLLAR_VOLUME) & (ret.abs() >= need)
    out = pd.DataFrame({"ticker": ret.index, "ret": ret.to_numpy(), "close": raw.iloc[-1].to_numpy(),
                        "market_cap": [float(c) or None for c in cap], "dollar_volume": dv.reindex(ret.index).to_numpy()})[ok.to_numpy()]
    out["market_cap"] = out["market_cap"].astype(object).where(out["market_cap"].notna(), None)
    return out.iloc[out["ret"].abs().argsort(kind="stable")[::-1]].reset_index(drop=True)


def earnings_sessions(earn: pd.DataFrame, days: list[str]) -> set:
    """(ticker, session) pairs whose close-to-close move holds the reaction to a report. A report
    with no stated time counts for both sessions it could move."""
    d = np.asarray(days)
    e = earn[["ticker", "report_date", "timing"]].dropna(subset=["report_date"])
    i = np.searchsorted(d, e["report_date"].astype(str).to_numpy())
    t = e["timing"].fillna("").astype(str).str.lower()
    out = set()
    for m, k in ((~t.str.contains("after"), 0), (~t.str.contains("before"), 1)):
        j = i[m.to_numpy()] + k
        good = j < len(d)
        out |= set(zip(e["ticker"][m].to_numpy()[good], d[j[good]]))
    return out


def _lean(cell: dict) -> dict:
    """What the study says about one group and hold, in the page's words."""
    v, trade, fade = cell.get("verdict"), cell.get("trade"), cell.get("fade") or 0
    if trade and (fade > 0) != (trade == "fade"):    # the average move and the average day disagree
        v = "no evidence"
    return {"n": cell["n"], "fade": cell.get("fade"), "t": cell.get("t"), "win": cell.get("win"),
            "lean": trade if v in ("pass", "suggestive") else None, "strength": v}


def unconfirmed(ret: float, why: str) -> bool:
    """An extreme move that no headline explains: the price itself needs checking."""
    return why == "none" and (ret >= UNLIKELY_UP or ret <= UNLIKELY_DOWN)


def evidence(study: dict, ret: float, why: str, reported: bool) -> dict | None:
    """What past moves of this kind did next: by reason for 10%+ moves when that group was large enough
    to judge, else by size."""
    if not study:
        return None
    side, a = ("up" if ret > 0 else "down"), abs(ret)
    by = study["reason"].get(f"{side}/{why}") if a >= MIN_MOVE else None
    if by and by["5"].get("verdict") != "too few":
        return {"basis": "reason", **{h: _lean(by[h]) for h in HOLDS}}
    band = "20+" if a >= 0.2 else "10-20" if a >= 0.1 else "5-10"
    cell = study["size"].get(f"{side}/{band}/{'earnings' if reported or why == 'earnings' else 'other'}")
    return {"basis": "size", **{h: _lean(cell[h]) for h in HOLDS}} if cell else None


def summary(study: dict) -> list[dict]:
    """The study's table by reason, for the page."""
    out = []
    for key, r in (study.get("reason") or {}).items():
        side, why = key.split("/")
        if r["5"].get("verdict") != "too few":
            out.append({"side": side, "reason": why, "label": LABELS[why], **{h: _lean(r[h]) for h in HOLDS}})
    return sorted(out, key=lambda x: (x["side"] != "up", -x["5"]["n"]))

"""Conviction: one deterministic 0-100 score per lead, from evidence known before the open.

Version 2 (2026-12-24, docs/superpowers/specs/2026-12-24-simple-score-design.md): on 13 years of
rebuilt lists the old parts did not sort TESTED (lab) leads, so those leads use only what held up
or was never tested (on a scale of 68):

  evidence   0..30  as below.
  strength   0..25  shorts: percentile x 25. Longs: 22.5 for every name — their order within a
                    list has no evidence, so they score alike.
  agreement  0..10  another engine's list (+5 each).
  conflicts -10..0  the same ticker on a list the other way.
  A report due inside the hold and a barely moving stock take no points; they are `notes`.

Setup and screen leads were not part of that test and keep the original five parts, summed and
rescaled to 0-100 (max raw 85):

  evidence   0..30  what stands behind the idea: a lab-tested signal (24), a legacy setup
                    (12 with too little record, else 15), a screen (10) — moved up to +-6
                    by that book's live record in the ledger (mean excess return vs SPY,
                    +-2% saturates), once it has MIN_RECORD outcomes.
  strength   0..25  the lead's own strength (its signal percentile), 0..1 x 25.
  agreement  0..20  independent support: the same ticker the same way from another ENGINE
                    (+5 each, max 10) — the lab's lists (all and large caps, every bucket)
                    are one engine, the legacy setups another, each screen its own; a
                    ticker on three lists of one engine is one opinion, not three; for lab
                    leads, each extra kind of DATA at the extreme decile (+5 each, max 10) —
                    price, earnings, insider, news; reversal and lottery are both price; insider buying in 30 days for a long
                    (+6); an earnings beat (long) or miss (short) in the last 30 days (+5).
  conflicts -15..0  the same ticker on a list the OTHER way (-10); an earnings report
                    inside the holding period (-5, only when Context.earnings_next is given —
                    the event store holds past reports, not a forward calendar, so today
                    this term is inactive); a stock barely moving (ATR < 0.8%), which
                    usually means a pending deal (-10).
  fit        0..10  liquidity ($20M+/day +3, $5M+ +1); a stop 0.5-3 ATR away (+3); going
                    with the market — long when SPY is above its 50-day average, short
                    below (+4; +2 when the regime is unknown).

Tiers: High >= 70, Medium 50-69, Low < 50. The ledger journals the score and its parts and
reports results by tier, which is the test of whether the score means anything.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np
import pandas as pd

from barstore.lab.registry import BUCKET_HORIZONS

SCORE_VERSION = 2
MAX_RAW = 85.0
MAX_RAW_TESTED = 68.0                         # fixed in the design; 65 can be reached
TIED_STRENGTH = 22.5                          # the middle of the top fifth the lab tested
MIN_RECORD = 30
LONG_HOLD_BUCKET = 4                          # this bucket and up hold ~a month or longer
EXTREME = 0.90
CALM_ATR = 0.008
FRESH_DAYS = 30

RecordKey = tuple[str, int, str, str]          # (source, bucket, setup, direction)


def kind_of(source: str) -> str:
    if source in ("lab", "lab_large"):
        return "tested"
    if source == "legacy":
        return "setup"
    return "screen"


def engine_of(source: str) -> str:
    """Lists built by the same code from the same inputs are one source of evidence."""
    return "lab" if source in ("lab", "lab_large") else str(source)


def version_of(parts) -> int:
    """Which score wrote these conviction_parts; rows from before versions were kept are 1."""
    try:
        return int(json.loads(parts).get("version", 1))
    except (TypeError, ValueError, AttributeError):
        return 1


def tier_of(conviction: float) -> str:
    return "High" if conviction >= 70 else "Medium" if conviction >= 50 else "Low"


def setup_record(outcomes: pd.DataFrame, as_of: str) -> dict[RecordKey, tuple[int, float, int | None]]:
    """Each book's live record from leads published BEFORE `as_of`: (n, mean excess return
    vs SPY, sessions it was measured over — None means each lead's own holding period).

    One horizon per book, never a mix: the holding period when known; else, for books held a
    month or longer, 21 sessions once MIN_RECORD leads are that old, then 10; else 5. A 1-12
    month idea judged on its first week hid most of its loss (2026-12-24: bucket 6 was -1.2%
    at 5 sessions and -4.2% at 21)."""
    if outcomes is None or outcomes.empty:
        return {}
    o = outcomes[outcomes["as_of"].astype(str) < as_of]
    out: dict[RecordKey, tuple[int, float, int | None]] = {}
    for (s, b, st, d), g in o.groupby(["source", "bucket", "setup", "direction"]):
        long_hold = int(b) >= LONG_HOLD_BUCKET
        choices = [("excess_hold", None, 1)]
        if long_hold:
            choices += [("excess_21d", 21, MIN_RECORD), ("excess_10d", 10, MIN_RECORD)]
        for col, days, need in [*choices, ("excess_5d", 5, 1)]:
            x = g[col].dropna() if col in g.columns else pd.Series(dtype="float64")
            if len(x) >= need:
                out[(str(s), int(b), str(st), str(d))] = (len(x), float(x.mean()), days)
                break
    return out


@dataclass
class Context:
    as_of: str
    record: dict = field(default_factory=dict)
    insider_buyers: set = field(default_factory=set)          # tickers with 30-day buying
    earnings_last: dict = field(default_factory=dict)         # ticker -> (date, actual-est)
    earnings_next: dict = field(default_factory=dict)         # ticker -> next report date
    regime: str | None = None                                 # "up" | "down" | None


def _hold_days(row) -> int:
    hb = row.get("hold_bars")
    if hb is not None and pd.notna(hb) and hb > 0:
        return int(hb)
    return BUCKET_HORIZONS.get(int(row["bucket"]), (5,))[0]


def _evidence(row, ctx: Context) -> float:
    kind = kind_of(str(row["source"]))
    rec = ctx.record.get((str(row["source"]), int(row["bucket"]), str(row["setup"]),
                          str(row["side"])))
    has = rec is not None and rec[0] >= MIN_RECORD
    base = {"tested": 24.0, "setup": 15.0 if has else 12.0, "screen": 10.0}[kind]
    adj = float(np.clip(rec[1] / 0.02, -1, 1)) * 6.0 if has else 0.0
    return float(np.clip(base + adj, 0, 30))


DATA_OF_FAMILY = {"earnings": "earnings", "insider": "insider", "sentiment": "news"}


def _families_extreme(signals: str, side: str) -> int:
    """Distinct kinds of data with a signal at the extreme decile for this side."""
    if not signals:
        return 0
    try:
        items = json.loads(signals)
    except (TypeError, ValueError):
        return 0
    fams = set()
    for e in items:
        p = e.get("percentile")
        if p is None:
            continue
        oriented = p if side == "long" else 1.0 - p
        if oriented >= EXTREME:
            fams.add(DATA_OF_FAMILY.get(e.get("family"), "price"))
    return len(fams)


def _fresh(d: str, as_of: str) -> bool:
    return date.fromisoformat(as_of) - date.fromisoformat(d) <= timedelta(days=FRESH_DAYS)


def score(leads: pd.DataFrame, ctx: Context) -> pd.DataFrame:
    """`leads` needs ticker, side, bucket, source, setup, strength, signals, risk_atr,
    atr_pct, dollar_volume, hold_bars. Returns a copy with conviction, tier and
    conviction_parts (JSON: the parts, `notes` and the score `version`)."""
    out = leads.copy()
    if out.empty:
        for c in ("conviction", "tier", "conviction_parts"):
            out[c] = pd.Series(dtype="object")
        return out
    lists: dict[tuple[str, str], set] = {}
    for t, s, src in zip(out["ticker"], out["side"], out["source"]):
        lists.setdefault((t, s), set()).add(engine_of(str(src)))
    convs, tiers, parts = [], [], []
    for _, r in out.iterrows():
        t, side = r["ticker"], str(r["side"])
        tested = kind_of(str(r["source"])) == "tested"
        ev = _evidence(r, ctx)
        st = float(np.clip(r.get("strength") if pd.notna(r.get("strength")) else 0, 0, 1)) * 25
        others = len(lists.get((t, side), set()) - {engine_of(str(r["source"]))})
        other_side = (t, "short" if side == "long" else "long") in lists
        nxt = ctx.earnings_next.get(t)
        report_due = bool(nxt) and date.fromisoformat(nxt) <= date.fromisoformat(ctx.as_of) + \
            timedelta(days=round(_hold_days(r) * 7 / 5))
        atr = r.get("atr_pct")
        calm = atr is not None and pd.notna(atr) and atr < CALM_ATR
        notes = ([f"reports {nxt}, inside the holding period"] if report_due else []) \
            + (["barely moving: possible pending deal"] if calm else [])
        ag = min(others * 5, 10)
        if tested:
            st = st if side == "short" else TIED_STRENGTH
            cf = -10 if other_side else 0
            c = int(round(100 * float(np.clip(ev + st + ag + cf, 0, MAX_RAW_TESTED)) / MAX_RAW_TESTED))
            convs.append(c)
            tiers.append(tier_of(c))
            parts.append(json.dumps({"evidence": round(ev, 1), "strength": round(st, 1), "agreement": ag,
                                     "conflicts": cf, "notes": notes, "version": SCORE_VERSION}))
            continue
        ag += min(max(_families_extreme(r.get("signals") or "", side) - 1, 0) * 5, 10)
        if side == "long" and t in ctx.insider_buyers:
            ag += 6
        last = ctx.earnings_last.get(t)
        if last and _fresh(last[0], ctx.as_of) and last[1] is not None and pd.notna(last[1]):
            if (side == "long" and last[1] > 0) or (side == "short" and last[1] < 0):
                ag += 5
        ag = min(ag, 20)
        cf = 0
        if other_side:
            cf -= 10
        if report_due:
            cf -= 5
        if calm:
            cf -= 10
        cf = max(cf, -15)
        dv = r.get("dollar_volume")
        fit = 3 if (dv is not None and pd.notna(dv) and dv >= 20e6) else \
            1 if (dv is not None and pd.notna(dv) and dv >= 5e6) else 0
        ra = r.get("risk_atr")
        fit += 3 if (ra is not None and pd.notna(ra) and 0.5 <= ra <= 3) else 0
        if ctx.regime is None:
            fit += 2
        elif (side == "long") == (ctx.regime == "up"):
            fit += 4
        raw = ev + st + ag + cf + fit
        c = int(round(100 * float(np.clip(raw, 0, MAX_RAW)) / MAX_RAW))
        convs.append(c)
        tiers.append(tier_of(c))
        parts.append(json.dumps({"evidence": round(ev, 1), "strength": round(st, 1),
                                 "agreement": ag, "conflicts": cf, "fit": fit,
                                 "notes": notes, "version": SCORE_VERSION}))
    out["conviction"], out["tier"], out["conviction_parts"] = convs, tiers, parts
    return out

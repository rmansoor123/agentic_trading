"""Evidence ledger — what actually happened to every published lead. Pure, no IO.

The system can say how a lead was constructed but not whether leads make money. This is
the only thing that answers that, and unlike a backtest it cannot be overfitted: leads
are recorded before the outcome exists.

Two halves:

* JOURNAL — every published lead, appended the day it is published, immutable. Carries
  the full context needed to slice results later: bucket, setup, regime, R:R, ATR,
  sector, and the code/config version that produced it. A journal missing provenance
  cannot distinguish "the setup stopped working" from "we changed the setup".

* OUTCOMES — forward returns stamped on each journaled lead as the bars arrive,
  evaluated at every point of the measurement grid regardless of which bucket issued
  the lead. That is deliberate: it lets the data say where a signal actually works
  rather than assuming it works at the horizon we filed it under.

Two evaluation methods, because they answer different questions:

* HORIZON return — enter next open, exit N bars later. Comparable across leads,
  and what IC-style analysis needs.
* TRADE simulation — enter next open, exit on stop, target, or horizon, whichever
  comes first. This is what the lead actually TOLD you to do, and its R-multiple is
  the number a desk would quote. A lead can have a positive horizon return and still
  be a loss because it was stopped out on day 2.

Both are recorded. Reporting only the first would flatter the system.

Returns are in the TRADE's direction: fwd/excess for a short are negated, so a short
whose stock falls is positive, and excess is measured against the benchmark in the same
direction (short: spy_fwd - raw_fwd).

`fwd_hold` / `excess_hold` are the number the lab validated: the stop-free return from the
next open to the close `hold_bars` sessions later (lab rows only; legacy rows have no
hold_bars and get NaN), in the trade's direction, and its excess vs the benchmark.

Two price bases, as of the latest bar, so a split inside a hold is not read as a move:

* HORIZON returns (fwd/excess, fwd_hold/excess_hold) use TOTAL-RETURN bars (splits and
  dividends) — the lab's returns and the total-return benchmark.
* The TRADE simulation uses SPLIT-ONLY bars (`trade_bars_by_ticker`). Stop and target
  are as-traded prices put on today's split basis by `rebase_levels`; comparing them to
  dividend-adjusted bars would drift longs toward their stop (and shorts toward their
  target) with every later dividend, and restate closed trades nightly.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from barstore.conviction import tier_of, version_of

# Every lead is evaluated at all of these, whatever bucket issued it.
GRID = (1, 3, 5, 10, 21, 63)

JOURNAL_COLUMNS = [
    "journaled_at", "as_of", "regime", "bucket", "bucket_name", "ticker", "sector",
    "setup", "direction", "strength", "entry", "stop", "target", "rr",
    "risk_atr", "reward_atr", "atr_pct", "dollar_volume", "market_cap", "code_version",
    "source", "lab_version", "hold_bars", "signals", "conviction", "conviction_parts",
]

OUTCOME_COLUMNS = (
    ["as_of", "ticker", "bucket", "setup", "regime", "direction", "source", "entry_px"]
    + [f"fwd_{h}d" for h in GRID]
    + [f"excess_{h}d" for h in GRID]
    + ["fwd_hold", "excess_hold"]
    + ["exit_reason", "exit_px", "bars_held", "realized_return", "r_multiple", "worked"]
    + ["conviction", "tier", "score_version"]
)

TIER_ORDER = ["High", "Medium", "Low", "Unscored"]


@dataclass
class TradeResult:
    """What a lead's own stop and target would have produced."""
    exit_reason: str          # "stop" | "target" | "horizon" | "open"
    exit_px: float | None
    bars_held: int
    realized_return: float | None
    r_multiple: float | None


_PROVENANCE_DEFAULTS = {"source": "legacy", "lab_version": "", "hold_bars": np.nan,
                        "signals": "", "conviction": np.nan, "conviction_parts": ""}


def _tier(conviction) -> str:
    if conviction is None or pd.isna(conviction):
        return "Unscored"
    return tier_of(float(conviction))


def normalize_journal(journal: pd.DataFrame) -> pd.DataFrame:
    """Old journal rows predate lab leads: they are legacy, with no lab provenance."""
    j = journal.copy()
    for col, default in _PROVENANCE_DEFAULTS.items():
        if col not in j.columns:
            j[col] = default
        elif col == "source":
            j[col] = j[col].fillna("legacy").replace("", "legacy")
    return j


def journal_leads(leads: pd.DataFrame, journaled_at: str,
                  code_version: str = "", source: str | None = None) -> pd.DataFrame:
    """Shape published leads for the journal. Append-only; never rewrite a row.

    `journaled_at` is when we recorded it, `as_of` is the data date it was computed
    from — different fields on purpose, since a weekend rebuild journals Friday's leads.
    `source` overrides the leads' own `source` column; leads without one are legacy.
    """
    if leads is None or leads.empty:
        return pd.DataFrame(columns=JOURNAL_COLUMNS)
    leads = normalize_journal(leads)
    out = pd.DataFrame({c: leads.get(c) for c in JOURNAL_COLUMNS
                        if c not in ("journaled_at", "code_version")})
    if source is not None:
        out["source"] = source
    out["journaled_at"] = journaled_at
    out["code_version"] = code_version
    return out[JOURNAL_COLUMNS]


def rebase_levels(journal: pd.DataFrame, splits: pd.DataFrame,
                  end: str | None = None) -> pd.DataFrame:
    """Put journaled entry/stop/target (set on as-traded prices on `as_of`) on the basis
    of bars adjusted as of `end`: divide by the product of split ratios (`value`, new
    shares per old) for each split of that ticker with ex_date in (as_of, end].

    Splits only — the trade simulation runs on split-only bars, the same basis.
    """
    j = journal.copy()
    if j.empty or splits is None or splits.empty:
        return j
    sp = splits
    if "type" in sp.columns:
        sp = sp[sp["type"] == "split"]
    if end is not None:
        sp = sp[sp["ex_date"] <= end]
    by_ticker = {t: g for t, g in sp.groupby("ticker")}
    factors = []
    for t, as_of in zip(j["ticker"], j["as_of"]):
        g = by_ticker.get(t)
        f = float(g.loc[g["ex_date"] > as_of, "value"].astype(float).prod()) \
            if g is not None else 1.0
        factors.append(f)
    factors = np.asarray(factors, dtype=float)
    for col in ("entry", "stop", "target"):
        if col in j.columns:
            j[col] = j[col].astype(float) / factors
    return j


def _forward_bars(bars: pd.DataFrame, as_of: str) -> pd.DataFrame:
    """Bars strictly AFTER the signal date, oldest first.

    Strictly after, because the signal is only knowable once that day has closed — the
    close of `as_of` is not a price anyone could have traded on it.
    """
    fut = bars[bars["date"] > as_of].sort_values("date")
    return fut.reset_index(drop=True)


def horizon_returns(bars: pd.DataFrame, as_of: str, grid=GRID) -> dict:
    """Return from the next open to the close h bars later, for every h in the grid.

    None where there is not yet enough history — an unfilled horizon is missing data,
    never a zero.
    """
    fut = _forward_bars(bars, as_of)
    if fut.empty:
        return {"entry_px": None, **{f"fwd_{h}d": None for h in grid}}
    entry = float(fut.iloc[0]["open"])
    out = {"entry_px": entry}
    for h in grid:
        out[f"fwd_{h}d"] = (float(fut.iloc[h - 1]["close"]) / entry - 1.0
                            if entry and len(fut) >= h else None)
    return out


def hold_return(bars: pd.DataFrame, as_of: str, hold: int) -> float | None:
    """Raw return from the next open to the close `hold` bars later; None until then."""
    fut = _forward_bars(bars, as_of)
    if hold < 1 or len(fut) < hold:
        return None
    entry = float(fut.iloc[0]["open"])
    return float(fut.iloc[hold - 1]["close"]) / entry - 1.0 if entry else None


def simulate_trade(bars: pd.DataFrame, as_of: str, entry_ref: float,
                   stop: float, target: float, direction: str = "long",
                   max_bars: int = 63) -> TradeResult:
    """Walk forward bar by bar and exit on stop, target, or the horizon.

    Conservative on the ambiguous bar: when a single bar's range spans BOTH the stop
    and the target we assume the STOP filled. Daily bars cannot say which came first,
    and assuming the target would systematically flatter every result.
    """
    fut = _forward_bars(bars, as_of)
    if fut.empty:
        return TradeResult("open", None, 0, None, None)
    entry = float(fut.iloc[0]["open"])
    if not entry:
        return TradeResult("open", None, 0, None, None)
    risk = abs(entry - stop)
    long = direction.lower() in ("long", "buy")

    # A stop already breached at the entry bar's OPEN was never a live trade at that
    # level — the market gapped through it. Record it as a gap exit at the open rather
    # than pretending the stop filled at its stated price.
    first = fut.iloc[0]
    gapped = (float(first["open"]) <= stop) if long else (float(first["open"]) >= stop)
    if gapped:
        return TradeResult("gap_through_stop", entry, 1, 0.0, 0.0)      # bought and sold at the same open: 0 before costs

    for i in range(min(len(fut), max_bars)):
        o, hi, lo = (float(fut.iloc[i][k]) for k in ("open", "high", "low"))
        if i and o > 0:                    # the open comes first: past the stop or the target, it fills there and not at the stated price
            name = "stop" if (o <= stop if long else o >= stop) else "target" if (o >= target if long else o <= target) else None
            if name:
                ret = (o / entry - 1.0) if long else (1.0 - o / entry)
                return TradeResult(name, o, i + 1, ret, (ret * entry / risk) if risk else None)
        hit_stop = lo <= stop if long else hi >= stop
        hit_target = hi >= target if long else lo <= target
        if hit_stop:                       # checked first — see docstring
            ret = (stop / entry - 1.0) if long else (1.0 - stop / entry)
            return TradeResult("stop", stop, i + 1, ret,
                               (ret * entry / risk) if risk else None)
        if hit_target:
            ret = (target / entry - 1.0) if long else (1.0 - target / entry)
            return TradeResult("target", target, i + 1, ret,
                               (ret * entry / risk) if risk else None)

    n = min(len(fut), max_bars)
    if n < max_bars:                       # not enough history yet — still running
        return TradeResult("open", None, n, None, None)
    exit_px = float(fut.iloc[n - 1]["close"])
    ret = (exit_px / entry - 1.0) if long else (1.0 - exit_px / entry)
    return TradeResult("horizon", exit_px, n, ret,
                       (ret * entry / risk) if risk else None)


def evaluate(journal: pd.DataFrame, bars_by_ticker: dict,
             benchmark: pd.DataFrame | None = None, grid=GRID,
             max_bars: int = 63, trade_bars_by_ticker: dict | None = None) -> pd.DataFrame:
    """Stamp outcomes onto journaled leads. Rows without enough history are skipped.

    `bars_by_ticker` drive the horizon returns (total-return adjusted). When
    `trade_bars_by_ticker` is given, the stop/target/horizon trade simulation uses those
    bars instead (split-only adjusted, the basis of the rebased levels); a ticker missing
    from it falls back to its `bars_by_ticker` bars.

    Skipped rather than zero-filled: a lead published yesterday has no 21-day outcome,
    and recording one as 0 would drag every aggregate toward zero as the ledger grows.
    """
    journal = normalize_journal(journal)
    rows = []
    for _, r in journal.iterrows():
        bars = bars_by_ticker.get(r["ticker"])
        if bars is None or bars.empty:
            continue
        h = horizon_returns(bars, r["as_of"], grid)
        if h["entry_px"] is None:
            continue
        bench_h = (horizon_returns(benchmark, r["as_of"], grid)
                   if benchmark is not None and not benchmark.empty else {})
        raw_dir = r.get("direction")
        is_short = (isinstance(raw_dir, str) and raw_dir.lower() in ("short", "sell"))
        direction = "short" if is_short else "long"
        sign = -1.0 if is_short else 1.0
        hb = r.get("hold_bars")
        hold = int(hb) if hb is not None and pd.notna(hb) and hb > 0 else max_bars
        trade_bars = (trade_bars_by_ticker.get(r["ticker"])
                      if trade_bars_by_ticker is not None else None)
        if trade_bars is None or trade_bars.empty:
            trade_bars = bars
        trade = simulate_trade(trade_bars, r["as_of"], r["entry"], r["stop"], r["target"],
                               direction, hold)
        row = {
            "as_of": r["as_of"], "ticker": r["ticker"], "bucket": r["bucket"],
            "setup": r.get("setup"), "regime": r.get("regime"),
            "direction": direction, "source": r.get("source") or "legacy",
            "entry_px": h["entry_px"],
            "exit_reason": trade.exit_reason, "exit_px": trade.exit_px,
            "bars_held": trade.bars_held, "realized_return": trade.realized_return,
            "r_multiple": trade.r_multiple,
        }
        for g in grid:
            raw = h.get(f"fwd_{g}d")
            fwd = sign * raw if raw is not None else None
            row[f"fwd_{g}d"] = fwd
            b = bench_h.get(f"fwd_{g}d")
            row[f"excess_{g}d"] = (fwd - sign * b) if (fwd is not None and b is not None) else None
        fwd_hold = excess_hold = np.nan
        if hb is not None and pd.notna(hb) and hb > 0:
            raw = hold_return(bars, r["as_of"], int(hb))
            if raw is not None:
                fwd_hold = sign * raw
                b = (hold_return(benchmark, r["as_of"], int(hb))
                     if benchmark is not None and not benchmark.empty else None)
                if b is not None:
                    excess_hold = fwd_hold - sign * b
        row["fwd_hold"], row["excess_hold"] = fwd_hold, excess_hold
        row["worked"] = (trade.r_multiple > 0) if trade.r_multiple is not None else None
        row["conviction"] = r.get("conviction")
        row["tier"] = _tier(r.get("conviction"))
        row["score_version"] = version_of(r.get("conviction_parts"))
        rows.append(row)
    return pd.DataFrame(rows, columns=OUTCOME_COLUMNS)


def summarize(outcomes: pd.DataFrame, by: str = "bucket") -> pd.DataFrame:
    """Expectancy per group — the language a desk uses for discrete setups.

    Only CLOSED trades count toward hit rate and expectancy. Including still-open
    positions would report a hit rate on trades that have not finished.
    """
    if outcomes.empty:
        return pd.DataFrame()
    closed = outcomes[outcomes["r_multiple"].notna()]
    rows = []
    for key, g in (closed.groupby(by) if not closed.empty else []):
        r = g["r_multiple"]
        wins, losses = r[r > 0], r[r <= 0]
        hit = len(wins) / len(r) if len(r) else 0.0
        avg_win = float(wins.mean()) if len(wins) else 0.0
        avg_loss = float(-losses.mean()) if len(losses) else 0.0
        rows.append({
            by: key, "closed": len(r),
            "open": int((outcomes[outcomes[by] == key]["r_multiple"].isna()).sum()),
            "hit_rate": hit, "avg_win_R": avg_win, "avg_loss_R": avg_loss,
            "expectancy_R": hit * avg_win - (1 - hit) * avg_loss,
            "total_R": float(r.sum()),
            "stopped": int((g["exit_reason"] == "stop").sum()),
            "targeted": int((g["exit_reason"] == "target").sum()),
            "timed_out": int((g["exit_reason"] == "horizon").sum()),
            "median_bars": float(g["bars_held"].median()),
        })
    return pd.DataFrame(rows)


def decay_by_horizon(outcomes: pd.DataFrame, grid=GRID, by: str = "bucket") -> pd.DataFrame:
    """Mean forward return at each grid point, per `by` group (default bucket).

    Every lead is measured at every horizon, so this shows whether a bucket's edge
    actually lives at the horizon it claims — the thing the buckets assume and have
    never been checked on.
    """
    if outcomes.empty:
        return pd.DataFrame()
    rows = []
    for key, g in outcomes.groupby(by):
        row = {by: key, "n": len(g)}
        for h in grid:
            col = f"fwd_{h}d"
            vals = g[col].dropna()
            row[f"{h}d"] = float(vals.mean()) if len(vals) else np.nan
            row[f"{h}d_n"] = len(vals)
        rows.append(row)
    return pd.DataFrame(rows)


def by_conviction(outcomes: pd.DataFrame, horizons=(1, 3, 5, 10),
                  by: list[str] | str = "tier") -> pd.DataFrame:
    """The test of the conviction score: per tier (and optionally side), the mean excess
    return vs SPY and the share that beat SPY at each horizon, the excess at the lead's own
    holding period, and the win rate of closed trades. High should beat Medium should beat
    Low; if it does not, the score is not helping."""
    if outcomes.empty:
        return pd.DataFrame()
    by = [by] if isinstance(by, str) else list(by)
    rows = []
    for key, g in outcomes.groupby(by, sort=False):
        key = key if isinstance(key, tuple) else (key,)
        row = dict(zip(by, key))
        row["n"] = len(g)
        for h in horizons:
            v = g[f"excess_{h}d"].dropna()
            row[f"{h}d"] = float(v.mean()) if len(v) else np.nan
            row[f"{h}d_beat"] = float((v > 0).mean()) if len(v) else np.nan
            row[f"{h}d_n"] = len(v)
        hv = g["excess_hold"].dropna() if "excess_hold" in g.columns else pd.Series(dtype=float)
        row["hold"] = float(hv.mean()) if len(hv) else np.nan
        row["hold_n"] = len(hv)
        closed = g["r_multiple"].dropna()
        row["closed"] = len(closed)
        row["win_rate"] = float((closed > 0).mean()) if len(closed) else np.nan
        rows.append(row)
    out = pd.DataFrame(rows)
    order = {t: i for i, t in enumerate(TIER_ORDER)}
    return out.sort_values([*(["tier"] if "tier" in by else []), *[b for b in by if b != "tier"]],
                           key=lambda s: s.map(order) if s.name == "tier" else s
                           ).reset_index(drop=True)

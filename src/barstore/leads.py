"""Metrics -> leads. The chain that turns a metrics row into a tradeable lead.

    metrics.parquet          one row per ticker, every horizon-declared metric
      -> DETECT              run each bucket's setups; a name either matches or not
      -> CONSTRUCT           the setup emits entry / stop / target
      -> SIZE                shares and dollar risk from the risk budget
      -> GATE                R:R floor, one setup per ticker, per-sector cap
      -> RANK                by setup strength, then publish top N
    leads_by_bucket.parquet

Detection is boolean and comes first; ranking only orders names that already matched.
That ordering is the difference between this and the composite it replaces, which
ranked the whole universe by a weighted average and surfaced whatever had the most
extreme input.

Pure: takes frames and a config, returns a frame. No IO, no store, no clock.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from . import horizons as H
from .scoring.horizon_models import score_universe
from .scoring.regime_specs import spec_for_regime, applied_flips
from .setups.base import SetupContext, SetupMatch, TradePlan

LEAD_COLUMNS = [
    "as_of", "regime", "bucket", "bucket_name", "horizon_label", "ticker", "sector",
    "setup", "direction", "strength", "entry", "stop", "target",
    "risk_per_share", "reward_per_share", "rr", "risk_atr", "reward_atr",
    "shares", "position_dollars", "risk_dollars", "risk_pct_of_equity",
    "atr_pct", "adr_pct", "dollar_volume", "market_cap", "rationale",
]


@dataclass
class RiskBudget:
    """How much to risk. Sizing is impossible without this, so it is explicit.

    `equity=None` means "do not size" — leads still carry entry/stop/target and R:R,
    but shares and dollar risk are left null rather than invented.
    """
    equity: float | None = None
    risk_per_trade_pct: float = 0.01
    max_position_pct: float = 0.20
    max_positions: int = 10
    max_per_sector: int = 3

    def size(self, entry: float, stop: float) -> tuple[float | None, float | None, float | None]:
        """(shares, position_dollars, risk_dollars) — whole shares, capped by position size."""
        if not self.equity or entry <= 0:
            return None, None, None
        risk_per_share = abs(entry - stop)
        if risk_per_share <= 0:
            return None, None, None
        budget = self.equity * self.risk_per_trade_pct
        shares = float(int(budget / risk_per_share))
        cap = self.equity * self.max_position_pct
        if shares * entry > cap:
            shares = float(int(cap / entry))
        if shares <= 0:
            return None, None, None
        return shares, shares * entry, shares * risk_per_share


def _context(row: pd.Series, bars: pd.DataFrame, params: dict) -> SetupContext:
    """Build a setup context from a metrics row plus that ticker's bars.

    ATR is converted to DOLLARS here — `atr_pct` is a fraction, and every stop
    distance downstream is compared against price.
    """
    atr = float(row.get("atr_pct") or 0.0) * float(row.get("close") or 0.0)
    return SetupContext(ticker=row["ticker"], bars=bars, atr=atr,
                        indicators=row.to_dict(), params=params)


def _row(match: SetupMatch, row: pd.Series, horizon: H.Horizon,
         budget: RiskBudget, as_of: str) -> dict:
    plan = match.plan
    shares, dollars, risk_dollars = budget.size(plan.entry, plan.stop)
    atr = float(row.get("atr_pct") or 0.0) * float(row.get("close") or 0.0)
    return {
        "as_of": as_of,
        "regime": match.detail.get("regime"),
        "bucket": horizon.id, "bucket_name": horizon.name,
        "horizon_label": horizon.label,
        "ticker": row["ticker"], "sector": row.get("sector"),
        "setup": match.setup, "direction": match.direction,
        "strength": match.strength,
        "entry": plan.entry, "stop": plan.stop, "target": plan.target,
        "risk_per_share": plan.risk_per_share,
        "reward_per_share": plan.reward_per_share,
        "rr": plan.rr,
        "risk_atr": match.detail.get("risk_atr"),
        "reward_atr": match.detail.get("reward_atr"),
        "shares": shares, "position_dollars": dollars, "risk_dollars": risk_dollars,
        "risk_pct_of_equity": (risk_dollars / budget.equity) if (risk_dollars and budget.equity) else None,
        "atr_pct": row.get("atr_pct"), "adr_pct": row.get("adr_pct"),
        "dollar_volume": row.get("dollar_volume"), "market_cap": row.get("market_cap"),
        "rationale": " · ".join(match.reasons),
    }


def _apply_caps(df: pd.DataFrame, budget: RiskBudget, top_n: int) -> pd.DataFrame:
    """Rank by strength, then enforce one lead per ticker, a sector cap, and top-N.

    The sector cap exists because setups cluster: a market-wide pullback puts every
    name in one sector into the same bucket on the same day, and ten correlated
    positions is one position with ten times the size.
    """
    if df.empty:
        return df
    df = df.sort_values("strength", ascending=False)
    df = df.drop_duplicates("ticker", keep="first")
    if budget.max_per_sector:
        df = df.groupby(df["sector"].fillna("(none)"), group_keys=False, sort=False) \
               .head(budget.max_per_sector)
        df = df.sort_values("strength", ascending=False)
    return df.head(top_n).reset_index(drop=True)


def _composite_leads(metrics: pd.DataFrame, horizon: H.Horizon, spec: list,
                     weights: dict, params: dict, budget: RiskBudget,
                     as_of: str, top_n: int, regime: str | None = None) -> pd.DataFrame:
    """Rank the universe under a bucket's model, then construct a trade for the top N.

    Trade construction differs from a setup: there is no chart pattern supplying an
    entry or a stop, so both come from the horizon itself. The stop width is the
    bucket's own ATR band (a 6-month thesis cannot be run on a 1-ATR stop), and the
    target is what that horizon can plausibly travel — expected movement scales with
    ATR*sqrt(n), which is why the ceiling widens with the bucket.
    """
    cols = [c for c in metrics.columns if c not in ("ticker", "as_of")]
    matrix = {r["ticker"]: {c: (None if pd.isna(r[c]) else r[c]) for c in cols}
              for _, r in metrics.iterrows()}
    sectors = {r["ticker"]: r.get("sector") for _, r in metrics.iterrows()}

    # Orientations resolved for today's market state. Measured 2026-08-30: every
    # factor's IC spread across regimes exceeds its average IC, so a fixed orientation
    # averages a +0.03 and a -0.03 to nothing. Unmeasured or unknown regimes fall back
    # to the base spec, so behaviour is unchanged where there is no evidence.
    spec = spec_for_regime(spec, regime)
    scored = score_universe(matrix, spec, weights, sectors=sectors,
                            min_sector_size=int(params.get("min_sector_size", 10)),
                            min_coverage=float(params.get("min_coverage", 0.5)))
    if not scored:
        return pd.DataFrame(columns=LEAD_COLUMNS)

    ranked = sorted(scored.values(), key=lambda r: r.score, reverse=True)
    min_conf = float(params.get("min_confidence", 0.0))
    stop_mult = float(params.get("stop_atr", horizon.stop_atr[0]))
    reward_mult = float(params.get("reward_atr", horizon.stop_atr[1] * 2.0))
    min_rr = float(params.get("min_rr", 1.5))
    min_atr_pct = float(params.get("min_atr_pct", 0.01))

    rows = []
    for res in ranked:
        row = metrics[metrics["ticker"] == res.ticker].iloc[0]
        atr_pct = row.get("atr_pct")
        close = row.get("close")
        if not atr_pct or not close or float(atr_pct) < min_atr_pct:
            continue
        if res.confidence < min_conf:
            continue
        atr = float(atr_pct) * float(close)
        entry = float(close)
        plan = TradePlan("long", entry, entry - stop_mult * atr, entry + reward_mult * atr)
        if not plan.is_valid or plan.rr is None or plan.rr < min_rr:
            continue
        top = sorted(res.contributions.items(), key=lambda kv: -abs(kv[1]))[:4]
        match = SetupMatch(
            setup=f"composite_{horizon.name}", direction="long",
            strength=max(0.0, min(1.0, (res.score + 1) / 2)),
            reasons=[f"ranked #{len(rows) + 1} of {len(scored)} on the "
                     f"{horizon.name} model (score {res.score:+.3f})",
                     f"confidence {res.confidence:.0f} — {res.agreement * 100:.0f}% of active "
                     f"factors agree, {res.breadth * 100:.0f}% of categories, "
                     f"{res.coverage * 100:.0f}% covered",
                     "top factors: " + ", ".join(f"{k} {v:+.2f}" for k, v in top),
                     f"stop {stop_mult:.1f} ATR / target {reward_mult:.1f} ATR — "
                     f"sized to a {horizon.label} hold"]
                    + ([f"regime {regime}: "
                        + ", ".join(f"{k} {'+' if v > 0 else '-'}"
                                    for k, v in applied_flips(regime).items())]
                       if applied_flips(regime) else []),
            plan=plan,
            detail={"risk_atr": stop_mult, "reward_atr": reward_mult, "rr": plan.rr,
                    "regime": regime,
                    "confidence": res.confidence, "coverage": res.coverage,
                    "agreement": res.agreement, "breadth": res.breadth,
                    "category_scores": res.category_scores},
        )
        rows.append(_row(match, row, horizon, budget, as_of))
        if len(rows) >= top_n * 3:          # headroom for the sector cap
            break
    return _apply_caps(pd.DataFrame(rows, columns=LEAD_COLUMNS), budget, top_n)


def generate(metrics: pd.DataFrame, bars_by_ticker: dict, setups_by_bucket: dict,
             params_by_bucket: dict, budget: RiskBudget,
             as_of: str, top_n: int = 25,
             models_by_bucket: dict | None = None,
             regime: str | None = None) -> pd.DataFrame:
    """Run every bucket's setups and composite models, and return ranked leads."""
    out = []
    for bucket_id, (spec, weights) in (models_by_bucket or {}).items():
        out.append(_composite_leads(metrics, H.get(bucket_id), spec, weights,
                                    params_by_bucket.get(bucket_id, {}), budget,
                                    as_of, top_n, regime=regime))
    for bucket_id, setups in setups_by_bucket.items():
        horizon = H.get(bucket_id)
        params = params_by_bucket.get(bucket_id, {})
        rows = []
        for _, row in metrics.iterrows():
            bars = bars_by_ticker.get(row["ticker"])
            if bars is None or len(bars) < 30:
                continue
            ctx = _context(row, bars, params)
            for setup in setups:
                match = setup.detect(ctx)
                if match is not None:
                    rows.append(_row(match, row, horizon, budget, as_of))
        out.append(_apply_caps(pd.DataFrame(rows, columns=LEAD_COLUMNS), budget, top_n))
    result = pd.concat([d for d in out if not d.empty], ignore_index=True) \
        if any(not d.empty for d in out) else pd.DataFrame(columns=LEAD_COLUMNS)
    return result

"""Per-ticker research report — assembled ON REQUEST, never precomputed.

Answers, for one symbol: which buckets it qualifies for, which gates it failed and by
how much, where it ranks in the composite models, what trade levels apply, and how
similar setups have actually performed in the ledger.

DELIBERATELY ON DEMAND. Nothing here is precomputed or journaled, and asking about a
ticker does not make it a lead. A research request is a question, not a recommendation —
the moment reports are generated in bulk they become a second, unvalidated lead list
competing with the real one.

Every number is read from artifacts the nightly already produces (metrics, leads,
ledger) or computed from the same pure functions the pipeline uses, so a report can
never disagree with what the system would actually do.
"""
from __future__ import annotations

import json
import math
import os

import pandas as pd

from barstore import horizons as H
from barstore.config import load_config
from barstore.levels import all_levels, trading_zones
from barstore.scoring.horizon_models import MODEL_SPECS, DEFAULT_WEIGHTS, score_universe
from barstore.scoring.regime_specs import spec_for_regime
from barstore.setups.base import SetupContext
from barstore.setups.micro_swing import PullbackInUptrend
from barstore.setups.overnight import OversoldBounce, StrongCloseContinuation
from barstore.setups.swing import MomentumContinuation, BaseBreakout

_CONFIG = os.path.join(os.path.dirname(__file__), "..", "..", "config.yaml")

SETUPS = {2: [OversoldBounce(), StrongCloseContinuation()],
          3: [PullbackInUptrend()],
          4: [MomentumContinuation(), BaseBreakout()]}

# Which metric each setup gate reads, so a failure can report the actual value rather
# than just "did not match". Keyed by the config parameter name.
GATE_METRIC = {
    "ret_3d_max": ("ret_3d", "<="), "rsi_max": ("rsi", "<="), "rsi_min": ("rsi", ">="),
    "clv_max": ("clv", "<="), "clv_min": ("clv", ">="), "ret_1d_min": ("ret_1d", ">"),
    "dryup_max": ("volume_dryup", "<="), "contraction_max": ("range_contraction", "<="),
    "pct_52w_min": ("pct_52w", ">="), "adx_min": ("adx", ">="), "macd_min": ("macd", ">"),
    "rs_spy_min": ("rs_spy", ">"), "trend_template_min": ("trend_template", ">="),
    "mom_21_max": ("mom_21", "<="), "obv_min": ("obv_slope", ">="),
    "min_atr_pct": ("atr_pct", ">="),
}


def _clean(v):
    """JSON-safe. Two traps here, both hit in practice:

    NaN and inf are not valid JSON and break the client silently. And pandas values
    yield NUMPY scalars — numpy.bool_ and numpy.int64 are not JSON-serializable, and
    FastAPI's encoder fails on them with a message that names neither the field nor
    the type.
    """
    import numpy as np
    if isinstance(v, (np.bool_, bool)):
        return bool(v)
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.floating):
        v = float(v)
    if isinstance(v, float) and not math.isfinite(v):
        return None
    return v


def _passes(value, threshold, op) -> bool | None:
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return None
    return bool({"<=": value <= threshold, ">=": value >= threshold,
                 "<": value < threshold, ">": value > threshold}[op])


class ResearchService:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir

    # ---- inputs --------------------------------------------------------
    def _metrics(self) -> pd.DataFrame:
        return pd.read_parquet(os.path.join(self.data_dir, "metrics.parquet"))

    def _leads(self) -> pd.DataFrame:
        p = os.path.join(self.data_dir, "leads_by_bucket.parquet")
        return pd.read_parquet(p) if os.path.exists(p) else pd.DataFrame()

    def _outcomes(self) -> pd.DataFrame:
        p = os.path.join(self.data_dir, "lead_outcomes.parquet")
        return pd.read_parquet(p) if os.path.exists(p) else pd.DataFrame()

    def _config(self) -> dict:
        try:
            return load_config(os.path.abspath(_CONFIG)).leads
        except Exception:                                    # noqa: BLE001
            return {}

    # ---- report --------------------------------------------------------
    def report(self, ticker: str) -> dict:
        ticker = ticker.upper().strip()
        m = self._metrics()
        row = m[m["ticker"] == ticker]
        if row.empty:
            return {"ticker": ticker, "in_universe": False,
                    "reason": "not in the gated universe — the gate is US common stock, "
                              "market cap >= $300M, dollar volume >= $5M/day, price >= $5"}
        x = row.iloc[0]
        cfg = self._config()
        params = {int(k): v for k, v in (cfg.get("buckets", {}) or {}).items()}

        leads = self._leads()
        mine = leads[leads["ticker"] == ticker] if not leads.empty else pd.DataFrame()
        regime = (leads["regime"].dropna().iloc[0]
                  if not leads.empty and leads["regime"].notna().any() else None)

        return {
            "ticker": ticker, "in_universe": True,
            "as_of": str(x.get("as_of")), "regime": regime,
            "profile": self._profile(x),
            "is_lead": bool(not mine.empty),
            "leads": [self._lead_row(r) for _, r in mine.iterrows()],
            "levels": self._levels(x),
            "zones": self._zones(x),
            "setups": self._setups(x, params),
            "composites": self._composites(m, ticker, regime),
            "metrics": {c: _clean(x[c]) for c in m.columns
                        if c not in ("ticker", "as_of")},
            "evidence": self._evidence(mine),
        }

    def _levels(self, x) -> list[dict]:
        """Potential levels at every horizon, whether or not a setup matched.

        Shown for non-leads too — a report that cannot answer "where would the stop be"
        is not research. The caller renders them as POTENTIAL, never as a recommendation.
        """
        close = _clean(x.get("close"))
        atr_pct = _clean(x.get("atr_pct"))
        if not close or not atr_pct:
            return []
        lv = all_levels(close, atr_pct * close,
                        swing_low=_clean(x.get("swing_low_10")),
                        resistance=_clean(x.get("high_20")))
        return [{"bucket": int(l.bucket), "horizon": l.horizon,
                 "entry": _clean(l.entry), "stop": _clean(l.stop),
                 "target": _clean(l.target), "rr": _clean(l.rr),
                 "risk_pct": _clean(l.risk_pct), "risk_atr": _clean(l.risk_atr),
                 "reward_atr": _clean(l.reward_atr),
                 "stop_basis": l.stop_basis, "target_basis": l.target_basis,
                 "warning": l.warning} for l in lv]

    def _zones(self, x) -> dict | None:
        """Buy / stop / target ZONES anchored to structure, with the posture named.

        Levels answer "where would the stop be". Zones answer "where would I actually
        act" — nobody fills a position at one price, and the posture ('buy the zone',
        'wait for pullback', 'no tradeable zone') is the part a trader reads first.
        """
        close = _clean(x.get("close"))
        atr_pct = _clean(x.get("atr_pct"))
        if not close or not atr_pct:
            return None
        z = trading_zones(close, atr_pct * close,
                          swing_low=_clean(x.get("swing_low_10")),
                          high_20=_clean(x.get("high_20")),
                          ma50=_clean(x.get("ma50")), ma200=_clean(x.get("ma200")),
                          prior_low=_clean(x.get("pdl")), prior_high=_clean(x.get("pdh")))
        if z is None:
            return None
        return {
            "posture": z.posture, "entry_mid": _clean(z.entry_mid),
            "stop_trigger": _clean(z.stop_trigger), "risk_pct": _clean(z.risk_pct),
            "rr_t1": _clean(z.rr_t1), "rr_t2": _clean(z.rr_t2),
            "warnings": list(z.warnings),
            "zones": [{"kind": zz.kind, "low": _clean(zz.low), "high": _clean(zz.high),
                       "anchor": zz.anchor, "note": zz.note} for zz in z.zones],
        }

    def _profile(self, x) -> dict:
        return {"close": _clean(x.get("close")), "sector": x.get("sector"),
                "market_cap": _clean(x.get("market_cap")),
                "dollar_volume": _clean(x.get("dollar_volume")),
                "atr_pct": _clean(x.get("atr_pct")), "adr_pct": _clean(x.get("adr_pct")),
                "gap_rate": _clean(x.get("gap_rate")),
                "gap_continuation": _clean(x.get("gap_continuation"))}

    @staticmethod
    def _lead_row(r) -> dict:
        return {k: _clean(r.get(k)) for k in
                ("bucket", "bucket_name", "horizon_label", "setup", "direction",
                 "strength", "entry", "stop", "target", "rr", "risk_atr", "reward_atr",
                 "shares", "risk_dollars", "rationale")}

    def _setups(self, x, params) -> list[dict]:
        """Every setup evaluated gate by gate, with the actual value beside each.

        A gate that fails is far more informative than "no match" — it says what would
        have to change for this name to qualify.
        """
        out = []
        for bucket, setups in sorted(SETUPS.items()):
            for s in setups:
                p = (params.get(bucket, {}) or {}).get(s.name, {}) or {}
                gates = []
                for key, thr in sorted(p.items()):
                    if key not in GATE_METRIC:
                        continue
                    metric, op = GATE_METRIC[key]
                    val = _clean(x.get(metric))
                    gates.append({"gate": key, "metric": metric, "op": op,
                                  "threshold": thr, "value": val,
                                  "passes": _passes(val, thr, op)})
                failed = [g for g in gates if g["passes"] is False]
                # every field crossing the API boundary must be a plain Python type
                out.append({
                    "bucket": bucket, "setup": s.name,
                    "horizon": H.get(bucket).label,
                    "matched": bool(not failed and gates),
                    "gates": gates,
                    "failed_count": int(len(failed)),
                    "first_failure": failed[0]["gate"] if failed else None,
                })
        return out

    def _composites(self, m: pd.DataFrame, ticker: str, regime) -> list[dict]:
        """Rank in each composite bucket, scored exactly as the nightly scores it."""
        cols = [c for c in m.columns if c not in ("ticker", "as_of")]
        matrix = {r["ticker"]: {c: (None if pd.isna(r[c]) else r[c]) for c in cols}
                  for _, r in m.iterrows()}
        sectors = {r["ticker"]: r.get("sector") for _, r in m.iterrows()}
        out = []
        for b in sorted(MODEL_SPECS):
            spec = spec_for_regime(MODEL_SPECS[b], regime)
            scored = score_universe(matrix, spec, DEFAULT_WEIGHTS[b], sectors=sectors)
            if ticker not in scored:
                out.append({"bucket": b, "name": H.get(b).name, "ranked": False,
                            "reason": "below the coverage floor — too many factors missing"})
                continue
            r = scored[ticker]
            ranked = sorted(scored.values(), key=lambda z: -z.score)
            pos = next(i for i, z in enumerate(ranked, 1) if z.ticker == ticker)
            out.append({
                "bucket": b, "name": H.get(b).name, "horizon": H.get(b).label,
                "ranked": True, "score": _clean(r.score), "rank": pos,
                "universe": int(len(scored)),
                "percentile": _clean(1 - pos / len(scored)),
                "confidence": _clean(r.confidence), "coverage": _clean(r.coverage),
                "agreement": _clean(r.agreement), "breadth": _clean(r.breadth),
                "categories": {k: _clean(v) for k, v in r.category_scores.items()},
                "top_factors": [{"factor": k, "value": _clean(v)} for k, v in
                                sorted(r.contributions.items(),
                                       key=lambda kv: -abs(kv[1]))[:6]],
            })
        return out

    def _evidence(self, mine: pd.DataFrame) -> dict:
        """How the relevant setups have actually performed in the ledger.

        Reports counts alongside every rate — an expectancy on 3 closed trades is a
        number, not evidence, and the caller must be able to see which it is.
        """
        o = self._outcomes()
        if o.empty:
            return {"available": False,
                    "note": "no outcomes recorded yet — the ledger needs closed trades"}
        closed = o[o["r_multiple"].notna()]
        setups = list(mine["setup"].unique()) if not mine.empty else []
        rows = []
        for setup in (setups or list(closed["setup"].dropna().unique())):
            g = closed[closed["setup"] == setup]
            if g.empty:
                continue
            r = g["r_multiple"]
            wins = r[r > 0]
            rows.append({
                "setup": setup, "closed": int(len(r)), "still_open": int(
                    (o[o["setup"] == setup]["r_multiple"].isna()).sum()),
                "hit_rate": _clean(len(wins) / len(r)),
                "expectancy_R": _clean(float(r.mean())),
                "caveat": "too few closed trades to read" if len(r) < 30 else None,
            })
        return {"available": bool(rows), "setups": rows,
                "note": "Ledger evidence is FORWARD-ONLY — leads recorded before their "
                        "outcome existed. Counts are shown so a small sample is visible."}

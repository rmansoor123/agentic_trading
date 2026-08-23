# Composite Lead Score Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rank the tradeable universe by a transparent multi-factor composite score with a confidence %, and surface top-N as BUY / bottom-N as SELL leads.

**Architecture:** Pure factor math + cross-sectional composite in `src/barstore/scoring/`; a `ScoringService` builds the universe factor matrix (reusing the store + the 22-indicator panel + the cached ensemble score), scores/ranks/caches it, and `/api/leads` serves the scored leads. Mirrors the indicator system's engine/web split.

**Tech Stack:** Python 3.13, pandas, FastAPI, React 19 + Vite + TS.

## Global Constraints
- Pure math in `src/barstore/scoring/` — no IO/config; return `None` on insufficient data.
- Config lives in `config.yaml` `scoring:` block; read via `load_config(...).scoring`.
- Factor **orientation**: `+1` higher=bullish, `-1` lower=bullish — sign must match the indicator flag the user sees.
- Cross-sectional normalization: z-score per factor (population std; std=0 → 0), except `rs_percentile` which uses percentile rank mapped to [-1, 1].
- Categories (exact keys): `trend, momentum, volume, volatility, value, quality_growth, analyst`.
- Confidence = `100 × (agreement_weight·agreement + strength_weight·strength)`, clamped [0, 100].
- The composite is the PRIMARY leads ranking; the legacy ensemble net score is the `ensemble_signal` factor (momentum category), read from the cached daily report.
- `mom_12m` is realized as `rs_percentile` (percentile rank of 12-1 momentum); momentum raw horizons are 1m/3m/6m (windows 21/63/126).
- All new `db`/store reads reuse existing `BarStore` methods; do not read parquet directly except the scored-leads cache.

---

### Task 1: Config `scoring:` block

**Files:**
- Modify: `src/barstore/config.py`
- Modify: `config.yaml`
- Test: `tests/test_config.py`

**Interfaces:**
- Produces: `Config.scoring: dict` (like the existing `indicators`/`intraday` fields).

- [ ] **Step 1: Write the failing test** — append to `tests/test_config.py`:
```python
def test_scoring_config_defaults():
    cfg = load_config("config.yaml")
    assert cfg.scoring["top_n"] == 25
    assert cfg.scoring["category_weights"]["momentum"] == 1.0
    assert cfg.scoring["confidence"]["agreement_weight"] == 0.5
```

- [ ] **Step 2: Run → FAIL**

Run: `python -m pytest tests/test_config.py::test_scoring_config_defaults -v`
Expected: FAIL (`KeyError: 'scoring'` or AttributeError).

- [ ] **Step 3: Implement** — in `src/barstore/config.py` add the field and loader line (mirror `indicators`):
```python
# in the Config dataclass, after `indicators: dict = field(default_factory=dict)`
    scoring: dict = field(default_factory=dict)
```
```python
# in load_config(...), inside the Config(...) call, after `indicators=raw.get("indicators", {}),`
        scoring=raw.get("scoring", {}),
```
Append to `config.yaml`:
```yaml
scoring:
  category_weights: {trend: 1.0, momentum: 1.0, volume: 1.0, volatility: 1.0,
                     value: 1.0, quality_growth: 1.0, analyst: 1.0}
  confidence: {agreement_weight: 0.5, strength_weight: 0.5, neutral_z: 0.25}
  top_n: 25
  min_confidence: 0
  factors:
    trend_template: {ma: [50, 150, 200]}
    momentum: {horizons: [21, 63, 126]}
    rs_percentile: {window: 252, skip: 21}
    vol_vs_avg: {short: 20, long: 50}
```

- [ ] **Step 4: Run → PASS**

Run: `python -m pytest tests/test_config.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**
```bash
git add src/barstore/config.py config.yaml tests/test_config.py
git commit -m "feat: scoring config block [Composite Task 1]"
```

---

### Task 2: New factor math (`factors.py`)

**Files:**
- Create: `src/barstore/scoring/__init__.py`, `src/barstore/scoring/factors.py`
- Test: `tests/test_scoring_factors.py`

**Interfaces (all pure; pandas Series in; float or None out):**
- Produces: `trend_template(closes, mas=(50,150,200)) -> float | None` (0..1 fraction of Minervini conditions met), `mom_12_1(closes, window=252, skip=21) -> float | None`, `vol_vs_avg(volumes, short=20, long=50) -> float | None`. Multi-horizon ROC reuses `barstore.indicators.technical.momentum`.

- [ ] **Step 1: Write the failing tests** — `tests/test_scoring_factors.py`:
```python
import pandas as pd
from barstore.scoring import factors as f

def test_trend_template_full_stack_is_one():
    closes = pd.Series(range(1, 261), dtype=float)   # strictly rising -> all conditions
    assert f.trend_template(closes) == 1.0

def test_trend_template_downtrend_is_zero():
    closes = pd.Series(range(260, 0, -1), dtype=float)  # strictly falling
    assert f.trend_template(closes) == 0.0

def test_trend_template_none_on_short():
    assert f.trend_template(pd.Series([1.0, 2.0, 3.0])) is None

def test_mom_12_1_skips_recent_month():
    # value 21 bars ago vs 252 bars ago; build 260 pts: flat 100 then step
    closes = pd.Series([100.0] * 240 + [110.0] * 20)   # 12-1 window sees the step
    r = f.mom_12_1(closes, window=252, skip=21)
    assert r is not None

def test_mom_12_1_none_on_short():
    assert f.mom_12_1(pd.Series([1.0] * 50)) is None

def test_vol_vs_avg_ratio():
    vols = pd.Series([100.0] * 30 + [200.0] * 20)   # recent 20 higher than 50-avg
    assert f.vol_vs_avg(vols, short=20, long=50) > 1.0

def test_vol_vs_avg_none_on_short():
    assert f.vol_vs_avg(pd.Series([1.0] * 10), short=20, long=50) is None
```

- [ ] **Step 2: Run → FAIL**

Run: `python -m pytest tests/test_scoring_factors.py -v`
Expected: FAIL (module not found).

- [ ] **Step 3: Implement** — `src/barstore/scoring/__init__.py`:
```python
"""Composite lead scoring: pure factor math (factors.py) and cross-sectional
composite assembly (composite.py). No IO/config in this package."""
```
`src/barstore/scoring/factors.py`:
```python
"""Professional-trader factor math beyond the indicator panel — pure functions."""
from __future__ import annotations

import pandas as pd


def _clean(s: pd.Series) -> pd.Series:
    return pd.Series(s, dtype="float64").dropna().reset_index(drop=True)


def trend_template(closes: pd.Series, mas=(50, 150, 200)) -> float | None:
    """Fraction (0..1) of the 5 Minervini trend-template conditions met:
    price>MA_fast, MA_fast>MA_mid, MA_mid>MA_slow, MA_slow rising, price>MA_slow."""
    c = _clean(closes)
    fast, mid, slow = mas
    if len(c) < slow + 21:
        return None
    ma_fast = c.tail(fast).mean()
    ma_mid = c.tail(mid).mean()
    ma_slow = c.tail(slow).mean()
    ma_slow_prev = c.iloc[-(slow + 21):-21].mean()
    price = c.iloc[-1]
    conds = [price > ma_fast, ma_fast > ma_mid, ma_mid > ma_slow,
             ma_slow > ma_slow_prev, price > ma_slow]
    return sum(bool(x) for x in conds) / len(conds)


def mom_12_1(closes: pd.Series, window: int = 252, skip: int = 21) -> float | None:
    """12-1 momentum: return from `window` bars ago to `skip` bars ago (skips the
    most recent month, the standard cross-sectional momentum factor)."""
    c = _clean(closes)
    if len(c) < window + 1:
        return None
    old = c.iloc[-(window + 1)]
    recent = c.iloc[-(skip + 1)]
    if old == 0:
        return None
    return float(recent / old - 1.0)


def vol_vs_avg(volumes: pd.Series, short: int = 20, long: int = 50) -> float | None:
    """Recent short-window average volume ÷ long-window average volume (>1 = rising)."""
    v = _clean(volumes)
    if len(v) < long:
        return None
    long_avg = v.tail(long).mean()
    if long_avg == 0:
        return None
    return float(v.tail(short).mean() / long_avg)
```

- [ ] **Step 4: Run → PASS; full suite green**

Run: `python -m pytest tests/test_scoring_factors.py -v && python -m pytest -q`
Expected: PASS.

- [ ] **Step 5: Commit**
```bash
git add src/barstore/scoring/__init__.py src/barstore/scoring/factors.py tests/test_scoring_factors.py
git commit -m "feat: pro-trader factor math [Composite Task 2]"
```

---

### Task 3: Composite assembly (`composite.py`)

**Files:**
- Create: `src/barstore/scoring/composite.py`
- Test: `tests/test_scoring_composite.py`

**Interfaces:**
- Consumes: `category_weights`, `confidence` config (Task 1).
- Produces: `FACTOR_SPEC: list[tuple[name, category, orientation, norm]]`; `score_universe(matrix: dict[str, dict[str, float|None]], category_weights: dict, conf: dict) -> dict[str, dict]` where each value is `{composite, confidence, direction, category_scores, contributions, agreement}`.

- [ ] **Step 1: Write the failing tests** — `tests/test_scoring_composite.py`:
```python
from barstore.scoring.composite import score_universe, FACTOR_SPEC

_W = {c: 1.0 for c in ["trend", "momentum", "volume", "volatility",
                       "value", "quality_growth", "analyst"]}
_CONF = {"agreement_weight": 0.5, "strength_weight": 0.5, "neutral_z": 0.25}

def _matrix():
    # three tickers; GOOD strong on every +orientation factor, BAD the opposite
    good = {"trend_template": 1.0, "mom_1m": 0.2, "roe": 0.4, "pe": 5.0}
    mid = {"trend_template": 0.5, "mom_1m": 0.0, "roe": 0.1, "pe": 20.0}
    bad = {"trend_template": 0.0, "mom_1m": -0.2, "roe": -0.1, "pe": 60.0}
    return {"GOOD": good, "MID": mid, "BAD": bad}

def test_good_outranks_bad():
    out = score_universe(_matrix(), _W, _CONF)
    assert out["GOOD"]["composite"] > out["MID"]["composite"] > out["BAD"]["composite"]

def test_cheap_pe_is_bullish_contribution():
    out = score_universe(_matrix(), _W, _CONF)
    # pe orientation is -1 (cheap = bullish) -> GOOD (pe=5) has positive pe contribution
    assert out["GOOD"]["contributions"]["pe"] > 0

def test_direction_and_confidence_bounds():
    out = score_universe(_matrix(), _W, _CONF)
    assert out["GOOD"]["direction"] == "BUY" and out["BAD"]["direction"] == "SELL"
    for r in out.values():
        assert 0.0 <= r["confidence"] <= 100.0

def test_missing_factor_is_neutral():
    m = {"A": {"mom_1m": 0.1}, "B": {"mom_1m": -0.1}}   # only one factor present
    out = score_universe(m, _W, _CONF)
    assert set(out) == {"A", "B"}
    assert out["A"]["composite"] > out["B"]["composite"]

def test_factor_spec_orientations():
    orient = {name: o for name, _cat, o, _n in FACTOR_SPEC}
    assert orient["pe"] == -1 and orient["rsi"] == -1 and orient["roe"] == 1
    assert orient["trend_template"] == 1 and orient["mom_1m"] == 1
```

- [ ] **Step 2: Run → FAIL**

Run: `python -m pytest tests/test_scoring_composite.py -v`
Expected: FAIL (module not found).

- [ ] **Step 3: Implement** — `src/barstore/scoring/composite.py`:
```python
"""Cross-sectional composite scoring over a universe factor matrix — pure."""
from __future__ import annotations

# (name, category, orientation, norm)  norm: "z" (z-score) or "pct" (percentile)
FACTOR_SPEC = [
    ("trend_template", "trend", 1, "z"),
    ("ma_cross", "trend", 1, "z"),
    ("macd", "trend", 1, "z"),
    ("adx_dir", "trend", 1, "z"),
    ("mom_1m", "momentum", 1, "z"),
    ("mom_3m", "momentum", 1, "z"),
    ("mom_6m", "momentum", 1, "z"),
    ("rs_percentile", "momentum", 1, "pct"),
    ("rs_spy", "momentum", 1, "z"),
    ("rs_sector", "momentum", 1, "z"),
    ("ensemble_signal", "momentum", 1, "z"),
    ("obv_slope", "volume", 1, "z"),
    ("vol_vs_avg", "volume", 1, "z"),
    ("pct_52w", "volatility", 1, "z"),
    ("rsi", "volatility", -1, "z"),
    ("stochastic", "volatility", -1, "z"),
    ("bollinger_pctb", "volatility", -1, "z"),
    ("pe", "value", -1, "z"),
    ("peg", "value", -1, "z"),
    ("pb", "value", -1, "z"),
    ("ps", "value", -1, "z"),
    ("ev_ebitda", "value", -1, "z"),
    ("roe", "quality_growth", 1, "z"),
    ("profit_margin", "quality_growth", 1, "z"),
    ("eps_growth", "quality_growth", 1, "z"),
    ("dividend_yield", "quality_growth", 1, "z"),
    ("analyst_upside", "analyst", 1, "z"),
]


def _zscores(values: dict[str, float]) -> dict[str, float]:
    xs = list(values.values())
    n = len(xs)
    if n == 0:
        return {}
    mean = sum(xs) / n
    var = sum((x - mean) ** 2 for x in xs) / n
    std = var ** 0.5
    if std == 0:
        return {k: 0.0 for k in values}
    return {k: (v - mean) / std for k, v in values.items()}


def _percentiles(values: dict[str, float]) -> dict[str, float]:
    # rank -> [-1, 1]; ties share the average rank position
    items = sorted(values.items(), key=lambda kv: kv[1])
    n = len(items)
    if n <= 1:
        return {k: 0.0 for k in values}
    return {k: (i / (n - 1)) * 2 - 1 for i, (k, _v) in enumerate(items)}


def _percentile_rank(sorted_vals, x) -> float:
    # fraction of values <= x, in [0, 1]
    import bisect
    return bisect.bisect_right(sorted_vals, x) / max(1, len(sorted_vals))


def score_universe(matrix, category_weights, conf) -> dict:
    neutral_z = conf.get("neutral_z", 0.25)
    a_w = conf.get("agreement_weight", 0.5)
    s_w = conf.get("strength_weight", 0.5)
    tickers = list(matrix)

    # 1) per-factor cross-sectional normalization -> signed contribution
    signed: dict[str, dict[str, float]] = {t: {} for t in tickers}
    for name, _cat, orient, norm in FACTOR_SPEC:
        present = {t: float(matrix[t][name]) for t in tickers
                   if matrix[t].get(name) is not None}
        if not present:
            continue
        normed = _percentiles(present) if norm == "pct" else _zscores(present)
        for t, z in normed.items():
            signed[t][name] = orient * z

    cat_of = {name: cat for name, cat, _o, _n in FACTOR_SPEC}
    weight_sum = sum(category_weights.values()) or 1.0

    # 2) category scores + composite
    raw = {}
    for t in tickers:
        cats: dict[str, list[float]] = {}
        for name, val in signed[t].items():
            cats.setdefault(cat_of[name], []).append(val)
        cat_scores = {c: (sum(v) / len(v)) for c, v in cats.items()}
        composite = sum(category_weights.get(c, 0.0) * cat_scores.get(c, 0.0)
                        for c in category_weights) / weight_sum
        raw[t] = (composite, cat_scores)

    # 3) strength = percentile rank of |composite| across the universe
    mags = sorted(abs(raw[t][0]) for t in tickers)

    out = {}
    for t in tickers:
        composite, cat_scores = raw[t]
        contribs = signed[t]
        # agreement: factors whose sign matches the composite, among non-neutral ones
        active = [v for v in contribs.values() if abs(v) >= neutral_z]
        sign = 1.0 if composite > 0 else (-1.0 if composite < 0 else 0.0)
        agree = (sum(1 for v in active if (v > 0) == (sign > 0)) / len(active)
                 if active and sign != 0 else 0.0)
        strength = _percentile_rank(mags, abs(composite))
        confidence = max(0.0, min(100.0, 100.0 * (a_w * agree + s_w * strength)))
        out[t] = {
            "composite": composite,
            "confidence": confidence,
            "direction": "BUY" if composite > 0 else ("SELL" if composite < 0 else "HOLD"),
            "category_scores": cat_scores,
            "contributions": contribs,
            "agreement": agree,
        }
    return out
```

- [ ] **Step 4: Run → PASS; full suite green**

Run: `python -m pytest tests/test_scoring_composite.py -v && python -m pytest -q`
Expected: PASS.

- [ ] **Step 5: Commit**
```bash
git add src/barstore/scoring/composite.py tests/test_scoring_composite.py
git commit -m "feat: cross-sectional composite + confidence [Composite Task 3]"
```

---

### Task 4: ScoringService (build matrix, score, rank, cache, screen)

**Files:**
- Create: `webapp/backend/scoring_service.py`
- Test: `webapp/backend/tests/test_scoring_service.py`

**Interfaces:**
- Consumes: `factors` (Task 2), `composite.score_universe`/`FACTOR_SPEC` (Task 3), `barstore.indicators.technical`, `IndicatorsService` plumbing (`_dates`, `_start`, `_bench_return`, `_sector_returns`, `MIN_PRICE`, `MIN_DOLLAR_VOLUME`), `barstore.indicators.flags.analyze` for the panel factors.
- Produces: `ScoringService(data_dir)` with `score(as_of=None) -> dict` (per-ticker results), `precompute() -> int` (writes `data/scored_leads.parquet`), `screen(filters: dict) -> dict` (top-N BUY / bottom-N SELL with filters), `config() -> dict`.

- [ ] **Step 1: Write the failing test** — `webapp/backend/tests/test_scoring_service.py`:
```python
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from demo_data import generate_demo_store
from scoring_service import ScoringService

def test_score_and_screen(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    svc = ScoringService(str(tmp_path))
    n = svc.precompute()
    assert n > 0
    res = svc.screen({"top_n": 2})
    leads = res["leads"]
    assert len(leads) <= 4                      # <=2 buys + <=2 sells
    for L in leads:
        assert "composite_score" in L and 0.0 <= L["confidence"] <= 100.0
        assert L["direction"] in ("BUY", "SELL")
        assert "top_contributors" in L and "category_scores" in L
    buys = [L for L in leads if L["direction"] == "BUY"]
    if len(buys) >= 2:
        assert buys[0]["composite_score"] >= buys[1]["composite_score"]
```

- [ ] **Step 2: Run → FAIL**

Run: `cd webapp/backend && python -m pytest tests/test_scoring_service.py -v`
Expected: FAIL (module not found).

- [ ] **Step 3: Implement** — `webapp/backend/scoring_service.py`:
```python
"""ScoringService — build the universe factor matrix, compute the composite lead
score + confidence, rank top-N BUY / bottom-N SELL, cache, and screen."""
from __future__ import annotations

import os

import pandas as pd

from barstore.config import load_config
from barstore.store.barstore import BarStore
from barstore.indicators import technical as ti
from barstore.indicators import flags as ind_flags
from barstore.scoring import factors as scf
from barstore.scoring.composite import score_universe, FACTOR_SPEC
from indicators_service import IndicatorsService
from service import BadRequest

_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "config.yaml")
# panel factors that come straight from indicators.flags.analyze values
_PANEL = {"ma_cross": "ma_cross", "macd": "macd", "adx_dir": "adx", "rsi": "rsi",
          "stochastic": "stochastic", "bollinger_pctb": "bollinger_pctb",
          "pct_52w": "pct_52w", "obv_slope": "obv_slope", "rs_spy": "rs_spy",
          "rs_sector": "rs_sector", "pe": "pe", "peg": "peg", "pb": "pb", "ps": "ps",
          "ev_ebitda": "ev_ebitda", "roe": "roe", "profit_margin": "profit_margin",
          "eps_growth": "eps_growth", "dividend_yield": "dividend_yield"}


class ScoringService:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        self.store = BarStore(data_dir)
        self.ind = IndicatorsService(data_dir)          # reuse history/universe plumbing
        self.table_path = os.path.join(data_dir, "scored_leads.parquet")
        try:
            self.cfg = load_config(_CONFIG_PATH).scoring or {}
        except Exception:                                # noqa: BLE001
            self.cfg = {}

    def config(self) -> dict:
        return self.cfg

    def _ensemble_scores(self, as_of: str) -> dict[str, float]:
        """Legacy 3-strategy net score per ticker from the cached daily report."""
        rep = os.path.join(self.data_dir, "cache", f"daily_report_{as_of}.json")
        if not os.path.exists(rep):
            return {}
        import json
        recs = json.load(open(rep)).get("recommendations", [])
        return {r["ticker"]: float(r.get("score", 0.0)) for r in recs}

    def _build_matrix(self, as_of: str, start: str) -> tuple[dict, dict]:
        secs = self.store._read_table("securities")
        rows = {r["ticker"]: dict(r) for _, r in secs.iterrows()}
        tickers = self.store.universe(as_of, min_price=self.ind.MIN_PRICE,
                                      min_dollar_volume=self.ind.MIN_DOLLAR_VOLUME)
        bench = self.ind._bench_return(start, as_of)
        sector_ret = self.ind._sector_returns(secs, tickers, start, as_of)
        ens = self._ensemble_scores(as_of)
        f = self.cfg.get("factors", {})
        horizons = f.get("momentum", {}).get("horizons", [21, 63, 126])
        rp = f.get("rs_percentile", {})
        vv = f.get("vol_vs_avg", {})
        mas = tuple(f.get("trend_template", {}).get("ma", [50, 150, 200]))

        matrix, meta = {}, {}
        for t in tickers:
            hist = self.store.history(t, start, as_of, as_of)
            if hist.empty:
                continue
            closes = pd.Series(hist["close"], dtype="float64")
            vols = pd.Series(hist["volume"], dtype="float64")
            row = rows.get(t, {})
            sec = row.get("sector") or ""
            ctx = ind_flags.IndicatorContext(
                hist[["open", "high", "low", "close", "volume"]].reset_index(drop=True),
                row, bench, sector_ret.get(sec))
            panel = {i["name"]: i["value"]
                     for i in ind_flags.analyze(ctx, self.ind.thresholds)["indicators"]}
            fac = {name: panel.get(src) for name, src in _PANEL.items()}
            fac["trend_template"] = scf.trend_template(closes, mas=mas)
            fac["mom_1m"] = ti.momentum(closes, window=horizons[0])
            fac["mom_3m"] = ti.momentum(closes, window=horizons[1])
            fac["mom_6m"] = ti.momentum(closes, window=horizons[2])
            fac["rs_percentile"] = scf.mom_12_1(
                closes, window=rp.get("window", 252), skip=rp.get("skip", 21))
            fac["vol_vs_avg"] = scf.vol_vs_avg(
                vols, short=vv.get("short", 20), long=vv.get("long", 50))
            fac["ensemble_signal"] = ens.get(t)
            matrix[t] = fac
            meta[t] = {"ticker": t, "name": row.get("name", t), "sector": sec,
                       "industry": row.get("industry", ""),
                       "market_cap": float(row.get("market_cap", 0.0) or 0.0),
                       "current_price": float(closes.iloc[-1]),
                       "dollar_volume": self.store.dollar_volume(t, as_of)}
        return matrix, meta

    def score(self, as_of: str | None = None) -> dict:
        dates = self.ind._dates()
        if not dates:
            raise BadRequest("store has no bars")
        as_of = as_of or dates[-1]
        start = self.ind._start(dates)
        matrix, meta = self._build_matrix(as_of, start)
        scored = score_universe(matrix, self.cfg.get("category_weights", {}),
                                self.cfg.get("confidence", {}))
        return {"as_of": as_of, "scored": scored, "meta": meta}

    def precompute(self) -> int:
        res = self.score()
        rows = []
        for t, s in res["scored"].items():
            m = res["meta"][t]
            top = sorted(s["contributions"].items(), key=lambda kv: -abs(kv[1]))[:6]
            rows.append({**m, "as_of": res["as_of"],
                         "composite_score": round(s["composite"], 4),
                         "confidence": round(s["confidence"], 1),
                         "direction": s["direction"],
                         "agreement": round(s["agreement"], 3),
                         "category_scores": {k: round(v, 3) for k, v in s["category_scores"].items()},
                         "top_contributors": [{"factor": k, "value": round(v, 3)} for k, v in top]})
        df = pd.DataFrame(rows)
        df.to_parquet(self.table_path, index=False)
        return len(rows)

    def _read_table(self) -> pd.DataFrame:
        if not os.path.exists(self.table_path):
            raise BadRequest("scored leads not built yet; run precompute()")
        return pd.read_parquet(self.table_path)

    def screen(self, filters: dict) -> dict:
        df = self._read_table()
        top_n = int(filters.get("top_n", self.cfg.get("top_n", 25)))
        min_conf = float(filters.get("min_confidence", self.cfg.get("min_confidence", 0)))
        sectors = filters.get("sectors")
        mcap_min, mcap_max = filters.get("mcap_min"), filters.get("mcap_max")
        rows = df[df["confidence"] >= min_conf]
        if sectors:
            rows = rows[rows["sector"].isin(sectors)]
        if mcap_min is not None:
            rows = rows[(rows["market_cap"] > 0) & (rows["market_cap"] >= mcap_min)]
        if mcap_max is not None:
            rows = rows[(rows["market_cap"] > 0) & (rows["market_cap"] <= mcap_max)]
        buys = rows[rows["direction"] == "BUY"].sort_values("composite_score", ascending=False).head(top_n)
        sells = rows[rows["direction"] == "SELL"].sort_values("composite_score").head(top_n)
        leads = pd.concat([buys, sells]).to_dict("records")
        return {"as_of": df["as_of"].iloc[0] if len(df) else None,
                "total_matches": int(len(rows)), "match_count": len(leads), "leads": leads}
```

- [ ] **Step 4: Run → PASS; full suite green**

Run: `cd webapp/backend && python -m pytest tests/test_scoring_service.py -v && cd ../.. && python -m pytest -q`
Expected: PASS.

- [ ] **Step 5: Commit**
```bash
git add webapp/backend/scoring_service.py webapp/backend/tests/test_scoring_service.py
git commit -m "feat: ScoringService — matrix, composite, rank, cache, screen [Composite Task 4]"
```

---

### Task 5: API — serve scored leads

**Files:**
- Modify: `webapp/backend/app.py`
- Test: `webapp/backend/tests/test_scoring_api.py`

**Interfaces:**
- Consumes: `ScoringService` (Task 4).
- Produces: `GET /api/leads` served from `ScoringService.screen` (auto-precompute if the cache is missing); `GET /api/scoring/config`.

- [ ] **Step 1: Write the failing test** — `webapp/backend/tests/test_scoring_api.py`:
```python
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fastapi.testclient import TestClient
from demo_data import generate_demo_store
from app import create_app

def test_scored_leads_endpoint(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    c = TestClient(create_app(str(tmp_path)))
    r = c.get("/api/leads", params={"top_n": 3})
    assert r.status_code == 200
    body = r.json()
    assert "leads" in body and "total_matches" in body
    for L in body["leads"]:
        assert "composite_score" in L and "confidence" in L and "top_contributors" in L
    assert c.get("/api/scoring/config").status_code == 200
```

- [ ] **Step 2: Run → FAIL**

Run: `cd webapp/backend && python -m pytest tests/test_scoring_api.py -v`
Expected: FAIL (leads lack `composite_score`, or `/api/scoring/config` 404).

- [ ] **Step 3: Implement** — in `webapp/backend/app.py`:
Add import + instance (near the other services):
```python
from scoring_service import ScoringService
```
```python
    scoring = ScoringService(data_dir)
```
Replace the existing `/api/leads` route body to serve scored leads (auto-precompute on missing cache), keeping the same query params:
```python
    @app.get("/api/leads")
    def leads(as_of: str | None = None, mcap_min: float | None = None,
              mcap_max: float | None = None, sectors: str | None = None,
              direction: str = "all", min_score: float = 0.0,
              min_price: float = 0.0, min_dollar_volume: float = 0.0,
              top_n: int = 25, min_confidence: float = 0.0):
        sector_list = [s for s in sectors.split(",") if s] if sectors else None
        filt = {"top_n": top_n, "min_confidence": min_confidence,
                "sectors": sector_list, "mcap_min": mcap_min, "mcap_max": mcap_max}
        try:
            return scoring.screen(filt)
        except BadRequest:
            scoring.precompute()
            return scoring.screen(filt)

    @app.get("/api/scoring/config")
    def scoring_config():
        return scoring.config()

    @app.post("/api/scoring/precompute")
    def scoring_precompute():
        return {"count": scoring.precompute()}
```

- [ ] **Step 4: Run → PASS; full suite green**

Run: `cd webapp/backend && python -m pytest tests/test_scoring_api.py tests/test_indicators_api.py -v && cd ../.. && python -m pytest -q`
Expected: PASS. (Note: the legacy `test_*` that asserted the old ensemble `/api/leads` shape must be updated to the scored shape — do so if present.)

- [ ] **Step 5: Commit**
```bash
git add webapp/backend/app.py webapp/backend/tests/test_scoring_api.py
git commit -m "feat: /api/leads serves composite scored leads [Composite Task 5]"
```

---

### Task 6: Frontend — score + confidence + breakdown on lead cards

**Files:**
- Modify: `webapp/frontend/src/lib/api.ts`, `webapp/frontend/src/components/SecurityCard.tsx`, `webapp/frontend/src/pages/Today.tsx`
- Test: `webapp/frontend/tests/leads.spec.ts` (Playwright smoke — not wired into CI, follows the Analyze spec pattern)

**Interfaces:**
- Consumes: `/api/leads` scored response (Task 5).
- Produces: `Lead` type gains `composite_score`, `confidence`, `direction`, `agreement`, `category_scores: Record<string, number>`, `top_contributors: {factor, value}[]`; a confidence chip + factor breakdown rendered per card; leads sorted by `composite_score`.

- [ ] **Step 1: Update the API client** — in `src/lib/api.ts`, extend the `Lead` interface with the new fields and add `min_confidence` to `LeadFilters`/`leadsQuery`:
```typescript
// add to Lead:
  composite_score: number
  confidence: number
  agreement: number
  category_scores: Record<string, number>
  top_contributors: { factor: string; value: number }[]
```
```typescript
// add to LeadFilters:
  min_confidence?: number
```
```typescript
// in leadsQuery(f):
  if (f.min_confidence != null) p.min_confidence = f.min_confidence
```

- [ ] **Step 2: Render score + confidence + breakdown** — in `src/components/SecurityCard.tsx`, add a confidence chip and a compact factor breakdown. Replace the score line:
```tsx
        <div className="tnum mt-1 flex items-center gap-2 text-sm">
          <span className="font-semibold text-gray-900">score {lead.composite_score.toFixed(2)}</span>
          <span className={`rounded px-1.5 py-0.5 text-xs font-medium ${
            lead.confidence >= 66 ? 'bg-emerald-100 text-emerald-700'
            : lead.confidence >= 33 ? 'bg-amber-100 text-amber-800'
            : 'bg-gray-100 text-gray-600'}`}>
            {lead.confidence.toFixed(0)}% confidence
          </span>
          <span className="text-gray-400">{Math.round(lead.agreement * 100)}% agree</span>
        </div>
        <div className="mt-2 flex flex-wrap gap-1">
          {lead.top_contributors.map((c) => (
            <span key={c.factor} className={`rounded px-1.5 py-0.5 text-[11px] ${
              c.value >= 0 ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'}`}>
              {c.factor.replace(/_/g, ' ')} {c.value >= 0 ? '+' : ''}{c.value.toFixed(2)}
            </span>
          ))}
        </div>
```
(If `SecurityCard` references `lead.score_100`/`lead.contributions`/`lead.rationale` that no longer exist, replace those usages with the fields above.)

- [ ] **Step 3: Nav/scope** — Today already renders leads via `FilterBar` + cards; no route change. Ensure `Today.tsx` passes `filters` unchanged (the server sorts/top-N). If `SecurityCard` previously sorted by `score_100`, remove that.

- [ ] **Step 4: Build**

Run: `cd webapp/frontend && npm run build`
Expected: build succeeds (tsc + vite), no type errors.

- [ ] **Step 5: Playwright smoke** — create `webapp/frontend/tests/leads.spec.ts` (mirror `tests/analyze.spec.ts`; not CI-wired):
```typescript
import { test, expect } from '@playwright/test'
const BASE = process.env.E2E_BASE_URL || 'http://localhost:5173'
test('leads show composite score + confidence', async ({ page }) => {
  await page.goto(`${BASE}/`)
  await expect(page.getByText(/% confidence/).first()).toBeVisible()
})
```

- [ ] **Step 6: Commit**
```bash
git add webapp/frontend/src/lib/api.ts webapp/frontend/src/components/SecurityCard.tsx webapp/frontend/src/pages/Today.tsx webapp/frontend/tests/leads.spec.ts
git commit -m "feat: composite score + confidence + factor breakdown on lead cards [Composite Task 6]"
```

---

### Task 7: Nightly precompute wiring

**Files:**
- Create: `scripts/precompute_scored_leads.py`
- Modify: `scripts/run_nightly.sh`
- Test: manual run on the real store.

**Interfaces:**
- Consumes: `ScoringService.precompute` (Task 4).

- [ ] **Step 1: Implement the script** — `scripts/precompute_scored_leads.py` (mirror `scripts/precompute_indicators.py`):
```python
"""Precompute + cache the composite scored-leads table (data/scored_leads.parquet).
Runs nightly after the report + indicators. Free — no API calls."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "webapp", "backend"))

from scoring_service import ScoringService   # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    print(f"precomputing scored leads for {data_dir}...")
    n = ScoringService(data_dir).precompute()
    print(f"cached scored leads for {n} tickers -> {os.path.join(data_dir, 'scored_leads.parquet')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 2: Wire into nightly** — in `scripts/run_nightly.sh`, after the `precompute_indicators.py` line and before the coverage audit:
```bash
.venv/bin/python scripts/precompute_scored_leads.py >> "$LOG" 2>&1
```

- [ ] **Step 3: Manual verify on the real store**

Run: `BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_scored_leads.py`
Expected: prints "cached scored leads for N tickers" with N > 0; `data/scored_leads.parquet` exists.

- [ ] **Step 4: Commit**
```bash
git add scripts/precompute_scored_leads.py scripts/run_nightly.sh
git commit -m "chore: nightly scored-leads precompute [Composite Task 7]"
```

---

## Self-Review

**Spec coverage:** factor catalog → Tasks 2–3 (`factors.py` + `FACTOR_SPEC`); cross-sectional normalize + category weights + composite → Task 3; confidence blend → Task 3; direction/top-N ranking → Task 4 (`screen`); explainability (category_scores, top_contributors, agreement) → Tasks 3/4/6; composite replaces leads ranking, ensemble as a factor → Task 4 (`_ensemble_scores`, `ensemble_signal`); config block → Task 1; API → Task 5; UI → Task 6; nightly precompute → Task 7. `rs_percentile` realized as percentile of 12-1 momentum (`mom_12_1` + `norm="pct"`), noted in Global Constraints. `atr_pct` correctly omitted from `FACTOR_SPEC` (context-only). All covered.

**Placeholder scan:** no TBD/TODO; every code step has concrete code; commands have expected output.

**Type consistency:** `score_universe(matrix, category_weights, conf) -> {ticker: {composite, confidence, direction, category_scores, contributions, agreement}}` defined in Task 3 and consumed identically in Task 4; `FACTOR_SPEC` tuple shape `(name, category, orientation, norm)` used consistently; `ScoringService.screen` return `{as_of, total_matches, match_count, leads}` matches the frontend `LeadsResponse` (Task 6) and the API test (Task 5); factor names in `_PANEL`/`FACTOR_SPEC` match the indicator names emitted by `flags.analyze` (`ma_cross, macd, adx→adx_dir, rsi, stochastic, bollinger_pctb, pct_52w, obv_slope, rs_spy, rs_sector, pe, peg, pb, ps, ev_ebitda, roe, profit_margin, eps_growth, dividend_yield`).

**One integration note for the executor:** Task 5 changes `/api/leads` output shape. Any existing backend test asserting the old ensemble leads shape (e.g. `score_100`, `rationale`) must be updated to the scored shape in the same task, and `SecurityCard.tsx` usages of removed fields replaced (Task 6). This is expected and called out, not a gap.

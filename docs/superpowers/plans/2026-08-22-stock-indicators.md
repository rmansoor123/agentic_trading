# Per-Stock Indicator System Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement task-by-task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Compute ~22 technical/fundamental/relative indicators per stock, flag each bullish/bearish/neutral (config thresholds), and serve a per-stock Analyze page + universe flag-screening from a nightly-precomputed table.

**Architecture:** Pure indicator math in `src/barstore/indicators/` (unit-tested on crafted series); a service precomputes `data/indicators.parquet` (ticker × indicator value+flag) from bars + stored fundamentals; API + Analyze UI read it. Fundamentals fields expanded in `securities`.

**Tech Stack:** Python 3.13, pandas; FastAPI; React 19 + Vite + TS + Tailwind.

## Global Constraints
- **Deterministic, no LLM.** Every flag is a config-driven threshold on a real value.
- **TDD**; keep the full suite green (currently 215). Indicator math tested on crafted series.
- **All thresholds come from `config.yaml` `indicators:` block** — no hardcoded flag cutoffs in new code.
- **Pure math in `src/barstore/indicators/`** (no IO); precompute/API/UI in `webapp/`.
- **ATR% is context-only** (shown, not counted bull/bear). **Flagged = non-neutral.**
- Run tests: `.venv/bin/python -m pytest`. Commit each task. Momentum/RS window = **63 trading days**.

---

### Task 1: `indicators:` config block

**Files:** Modify `config.yaml`, `src/barstore/config.py`; Test `tests/test_config.py`

**Interfaces:** Produces `load_config(...).indicators` dict with per-indicator threshold sub-dicts (rsi `{oversold:30,overbought:70}`, ma_cross `{band:0.005}`, momentum `{days:63,up:0.10,down:-0.10}`, bollinger, stochastic `{low:20,high:80}`, pct_52w `{high:0.85,low:0.15}`, pe `{cheap:15,rich:30}`, peg `{cheap:1,rich:2}`, pb `{cheap:1,rich:5}`, ps `{cheap:2,rich:10}`, ev_ebitda `{cheap:10,rich:20}`, profit_margin `{good:0.15,bad:0.0}`, roe `{good:0.15,bad:0.0}`, dividend_yield `{good:0.03}`, eps_growth `{good:0.10,bad:0.0}`, rs `{days:63}`, analyst `{up:0.15,down:-0.05}`, adx `{trend:25,flat:20}`).

- [ ] **Step 1: failing test**
```python
def test_indicators_config_defaults():
    c = load_config("config.yaml").indicators
    assert c["rsi"]["oversold"] == 30 and c["rsi"]["overbought"] == 70
    assert c["momentum"]["days"] == 63
    assert c["pe"]["cheap"] == 15
```
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** add the `indicators:` block to `config.yaml` (all sub-dicts above) and expose `indicators` in `config.py` (mirror `criteria`: field + `raw.get("indicators", {})`).
- [ ] **Step 4:** run → PASS; full suite green.
- [ ] **Step 5:** `git commit -m "feat: indicators config block [Indicators Task 1]"`

---

### Task 2: Fundamentals column expansion

**Files:** Modify `src/barstore/store/schema.py` (`SECURITIES_COLUMNS`), `src/barstore/adapters/eodhd.py` (`fetch_metadata`), `webapp/backend/demo_data.py`, `scripts/ingest_full.py`, `scripts/ingest_fundamentals.py`, and every securities-writing test fixture; Test `tests/test_schema.py`, `tests/test_eodhd_adapter.py`

**Interfaces:** `SECURITIES_COLUMNS` gains `pe, peg, pb, ps, ev_ebitda, profit_margin, roe, dividend_yield, eps, eps_est_next_year, analyst_target` (float, 0.0 default). `fetch_metadata` returns them.

- [ ] **Step 1: failing tests**
```python
# test_schema.py
def test_securities_has_valuation_fields():
    from barstore.store import schema
    for c in ["pe","peg","pb","ps","ev_ebitda","profit_margin","roe","dividend_yield","analyst_target"]:
        assert c in schema.SECURITIES_COLUMNS

# test_eodhd_adapter.py — stub returns Highlights + Valuation
def test_fetch_metadata_includes_valuation():
    adapter = EODHDAdapter("tok", http_get=_stub_valuation)   # Highlights.PERatio=20, Valuation.PriceBookMRQ=3
    m = adapter.fetch_metadata("AAPL")
    assert m["pe"] == 20.0 and m["pb"] == 3.0
```
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** append the 11 columns to `SECURITIES_COLUMNS`. In `fetch_metadata`, read from `Highlights` (PERatio→pe, PEGRatio→peg, ProfitMargin→profit_margin, ReturnOnEquityTTM→roe, DividendYield→dividend_yield, EarningsShare→eps, EPSEstimateNextYear→eps_est_next_year, WallStreetTargetPrice→analyst_target) and `Valuation` (PriceBookMRQ→pb, PriceSalesTTM→ps, EnterpriseValueEbitda→ev_ebitda), each `float(x or 0.0)`; add all keys to the 403/404 degrade dict as 0.0. Add the columns (default 0.0) in `demo_data.py` securities rows, `ingest_full.fetch_ticker` security dict, and `ingest_fundamentals.update_fundamentals` (write the new keys when present). Grep `write_securities`/`SECURITIES_COLUMNS` across `tests/` and `webapp/backend/tests/` and add the columns to each securities fixture.
- [ ] **Step 4:** run tests + FULL suite green (fix any fixture that breaks on the schema change).
- [ ] **Step 5:** `git commit -m "feat: expand stored fundamentals (P/E, PEG, P/B, P/S, EV/EBITDA, margin, ROE, yield, EPS, analyst target) [Indicators Task 2]"`

> **RUN GATE:** after this task, `INGEST_ONLY_MISSING=` unset + a one-off `ingest_fundamentals.py` run (weekday, within quota) refreshes the real store's new fields. Code/tests here don't require it.

---

### Task 3: Technical indicator math

**Files:** Create `src/barstore/indicators/__init__.py`, `src/barstore/indicators/technical.py`; Test `tests/test_indicators_technical.py`

**Interfaces (all pure; input pandas Series/DataFrame, return float or dict, None if insufficient data):**
`rsi(closes, period=14)`, `macd(closes, fast=12, slow=26, signal=9)->{macd,signal,hist}`, `bollinger_pctb(closes, period=20, k=2.0)`, `ma_cross(closes)->{ma50,ma200,spread_pct}`, `adx(high,low,close,period=14)`, `atr_pct(high,low,close,period=14)`, `stochastic(high,low,close,k=14,d=3)->{k,d}`, `obv_slope(closes,volumes,window=20)`, `pct_52w(closes)`, `momentum(closes,window=63)`.

- [ ] **Step 1: failing tests** (deterministic on crafted series)
```python
import pandas as pd
from barstore.indicators import technical as ti

def test_rsi_all_up_is_100():
    assert ti.rsi(pd.Series([1,2,3,4,5,6,7,8,9,10,11,12,13,14,15]), period=14) == 100.0

def test_momentum_is_period_return():
    closes = pd.Series([10.0]*63 + [11.0])   # 64 pts; 63-day window
    assert abs(ti.momentum(closes, window=63) - (11/10 - 1)) < 1e-9

def test_ma_cross_spread_sign():
    up = pd.Series(list(range(1, 260)))      # rising -> ma50 > ma200
    assert ti.ma_cross(up)["spread_pct"] > 0

def test_pct_52w_position():
    closes = pd.Series([10.0] + [5.0]*250 + [20.0])   # low 5, high 20, last 20 -> pos 1.0
    assert abs(ti.pct_52w(closes) - 1.0) < 1e-9

def test_insufficient_history_returns_none():
    assert ti.rsi(pd.Series([1.0, 2.0]), period=14) is None
```
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement with pandas. `rsi`: Wilder's — gains/losses rolling mean, `100 - 100/(1+rs)`; all-up → RS inf → 100.0. `macd`: EMA fast−slow, signal EMA, hist=macd−signal. `bollinger_pctb`: (price − (sma−k·std)) / ((sma+k·std)−(sma−k·std)). `ma_cross`: tail(50).mean(), tail(200).mean(), spread=(ma50−ma200)/ma200. `adx`: standard DM/TR smoothing. `atr_pct`: ATR/last close. `stochastic`: %K=(close−llow)/(hhigh−llow)·100 over k, %D=SMA(%K,d). `obv_slope`: OBV cumulative (±volume by close change), slope sign of last `window`. `pct_52w`: (last−min)/(max−min) over last 252. `momentum`: last/closes.iloc[-(window+1)]−1. Each returns None when `len < needed`.
- [ ] **Step 4:** run → PASS; full suite green.
- [ ] **Step 5:** `git commit -m "feat: technical indicator math [Indicators Task 3]"`

---

### Task 4: Relative strength

**Files:** Create `src/barstore/indicators/relative.py`; Test `tests/test_indicators_relative.py`

**Interfaces:** `rel_strength(ticker_return: float, ref_return: float) -> float` (= ticker_return − ref_return). `window_return(closes, window=63) -> float | None`.

- [ ] **Step 1: failing test**
```python
import pandas as pd
from barstore.indicators.relative import rel_strength, window_return
def test_rel_strength_diff():
    assert abs(rel_strength(0.12, 0.05) - 0.07) < 1e-9
def test_window_return():
    assert abs(window_return(pd.Series([10.0]*63 + [12.0]), 63) - 0.2) < 1e-9
```
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement (trivial). `window_return` mirrors `momentum` (None if insufficient).
- [ ] **Step 4:** run → PASS; full suite green.
- [ ] **Step 5:** `git commit -m "feat: relative strength helpers [Indicators Task 4]"`

---

### Task 5: Flags catalog + analyze (assembly)

**Files:** Create `src/barstore/indicators/flags.py`; Test `tests/test_indicators_flags.py`

**Interfaces:**
- `IndicatorContext(history: pd.DataFrame, fundamentals: dict, bench_return: float | None, sector_return: float | None)`.
- `analyze(ctx: IndicatorContext, thresholds: dict) -> dict`: `{"indicators": [{"name","category","value","flag"}...], "tally": {"bullish","bearish","neutral"}}`. `flag` ∈ bullish|bearish|neutral (ATR% → flag "neutral", displayed as context). Missing/None value → flag "neutral".

- [ ] **Step 1: failing tests**
```python
import pandas as pd
from barstore.indicators.flags import analyze, IndicatorContext

def _rising(n=260): return pd.DataFrame({"open":range(1,n),"high":range(2,n+1),
    "low":range(0,n-1),"close":range(1,n),"volume":[1000]*(n-1)})

def test_analyze_has_all_categories_and_tally(THRESH):   # THRESH = load_config('config.yaml').indicators
    ctx = IndicatorContext(_rising(), {"pe":10.0,"roe":0.25,"dividend_yield":0.04,
        "analyst_target":300.0,"peg":0.5,"pb":0.8,"ps":1.0,"ev_ebitda":8.0,
        "profit_margin":0.2,"eps":5,"eps_est_next_year":6}, bench_return=0.0, sector_return=0.0)
    out = analyze(ctx, THRESH)
    cats = {i["category"] for i in out["indicators"]}
    assert {"trend","volatility","fundamental","relative"} <= cats
    assert out["tally"]["bullish"] + out["tally"]["bearish"] + out["tally"]["neutral"] == len(
        [i for i in out["indicators"] if i["name"] != "atr_pct"]) + 1   # atr counted neutral
    # cheap P/E (<15) is bullish
    pe = next(i for i in out["indicators"] if i["name"] == "pe")
    assert pe["flag"] == "bullish"
```
(Provide `THRESH` via a fixture: `@pytest.fixture def THRESH(): return load_config("config.yaml").indicators`.)
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement. Define a catalog list; each entry `(name, category, value_fn(ctx), classify_fn(value, thr))`. Technical value_fns call `technical.*` on `ctx.history`; fundamental read `ctx.fundamentals[...]` (None if 0/missing); relative use `window_return(ctx.history.close)` minus `ctx.bench_return`/`ctx.sector_return`; analyst use `(analyst_target-price)/price`. classify_fns apply the spec thresholds → bullish/bearish/neutral. `analyze` runs all, ATR% forced flag "neutral" (context), builds tally.
- [ ] **Step 4:** run → PASS; full suite green.
- [ ] **Step 5:** `git commit -m "feat: indicator flags catalog + analyze [Indicators Task 5]"`

---

### Task 6: IndicatorsService (precompute + analyze + screen)

**Files:** Create `webapp/backend/indicators_service.py`; Test `webapp/backend/tests/test_indicators_service.py`

**Interfaces:** `IndicatorsService(data_dir)`:
- `analyze(ticker) -> dict` — build `IndicatorContext` from the store (bounded ~300-bar adjusted history via `store.history`, securities row, SPY 63d return, sector-peer avg 63d return) and return `flags.analyze(...)` + `{ticker, as_of}`.
- `precompute() -> int` — analyze every liquid ticker, write long-form `data/indicators.parquet` (ticker, name, category, value, flag) + a per-ticker tally; returns count.
- `screen(flags: dict[str,str], min_bullish=0) -> list[dict]` — read `indicators.parquet`, return tickers whose rows satisfy every `name->flag` pair (and tally bullish ≥ min_bullish) with their tally.
- `catalog() -> list[dict]` — name, category, description per indicator.

- [ ] **Step 1: failing test**
```python
from demo_data import generate_demo_store
from indicators_service import IndicatorsService
def test_analyze_and_screen(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    svc = IndicatorsService(str(tmp_path))
    rep = svc.analyze("AAPL")
    assert "tally" in rep and any(i["name"] == "rsi" for i in rep["indicators"])
    n = svc.precompute()
    assert n > 0
    res = svc.screen({"ma_cross": "bullish"})
    assert isinstance(res, list)
```
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement. Sector avg: group securities by sector, mean of member `window_return`s (compute per-ticker 63d return once, cache). `precompute` iterates `store.universe(as_of)` (liquid) or all securities; writes parquet long-form. `screen` filters the cached frame. Guard: `analyze` on unknown ticker → BadRequest.
- [ ] **Step 4:** run → PASS; full suite green.
- [ ] **Step 5:** `git commit -m "feat: IndicatorsService — analyze, precompute table, screen [Indicators Task 6]"`

---

### Task 7: API routes

**Files:** Modify `webapp/backend/app.py`; Test `webapp/backend/tests/test_indicators_api.py`

**Interfaces:** `GET /api/indicators/catalog`, `GET /api/indicators/{ticker}`, `GET /api/indicators/screen?flags=rsi:bullish,ma_cross:bullish&min_bullish=0`. One module-level `IndicatorsService`.

- [ ] **Step 1: failing test**
```python
from fastapi.testclient import TestClient
from demo_data import generate_demo_store
from app import create_app
def test_indicators_endpoints(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    c = TestClient(create_app(str(tmp_path)))
    assert c.get("/api/indicators/catalog").status_code == 200
    r = c.get("/api/indicators/AAPL")
    assert r.status_code == 200 and "tally" in r.json()
    assert c.get("/api/indicators/screen", params={"flags":"ma_cross:bullish"}).status_code == 200
```
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** add routes delegating to the service; parse `flags` csv `name:flag` → dict. `precompute` is triggered by the nightly job / on first screen if the table is missing.
- [ ] **Step 4:** run → PASS; full suite green.
- [ ] **Step 5:** `git commit -m "feat: indicators API (catalog, per-ticker, screen) [Indicators Task 7]"`

---

### Task 8: Analyze UI page

**Files:** Create `webapp/frontend/src/pages/Analyze.tsx`; Modify `src/lib/api.ts`, `src/App.tsx`, `src/components/Layout.tsx`; Test `webapp/frontend/tests/analyze.spec.ts` (Playwright)

- [ ] **Step 1: api client** — add `indicators(ticker)`, `indicatorScreen(flags)`, `indicatorCatalog()` + types (`IndicatorReport`, `IndicatorRow`).
- [ ] **Step 2: Analyze.tsx** — a ticker search box → fetch `/api/indicators/{ticker}` → header tally chips (N bullish / N bearish / N neutral) + panel grouped by category (trend / volatility / fundamental / relative), each row: name · value · flag chip (green/red/grey). A "Screen" section: pick indicator+flag conditions → `/api/indicators/screen` → results table (ticker + tally), row click loads that ticker's panel.
- [ ] **Step 3: nav** — add `Analyze` route in `App.tsx` + sidebar link in `Layout.tsx`.
- [ ] **Step 4: build** — `cd webapp/frontend && npm run build` passes.
- [ ] **Step 5: Playwright smoke** — load `/analyze` → type `AAPL` → assert tally + at least one indicator row render → apply an `ma_cross:bullish` screen → assert results table appears.
- [ ] **Step 6:** `git commit -m "feat: Analyze page (per-stock indicators + flag screening) [Indicators Task 8]"`

---

## Self-Review

**Spec coverage:** fundamentals expansion → T2. Technical math → T3. Relative → T4. Flags catalog + classify + tally → T5. Precompute table + analyze + screen → T6. API → T7. Analyze page + screening UI → T8. Config `indicators:` → T1. Maintenance (nightly precompute + weekly fundamentals) → wired into the existing `run_nightly.sh` + a weekly fundamentals job as a follow-up step after T6 (noted). All spec components covered.

**Deferred (spec Out of Scope):** sector-relative valuation, historical/point-in-time indicators, extra indicators, composite score.

**Type consistency:** `technical.*` signatures used in T5 match T3; `IndicatorContext(history,fundamentals,bench_return,sector_return)` and `analyze(ctx,thresholds)->{indicators,tally}` defined in T5 and consumed by T6/T7/T8; `SECURITIES_COLUMNS` additions in T2 read by T6's fundamentals context; config `indicators` from T1 is the `thresholds` arg throughout.

**Maintenance note:** after T6, add `indicators_service precompute` to `scripts/run_nightly.sh` (after `refresh_report`) and schedule a weekly `ingest_fundamentals.py` (launchd, e.g. Sunday) — small config steps folded into the T6/deploy commit.

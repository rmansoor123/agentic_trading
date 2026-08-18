# Professional Leads View — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the Today page into a professional leads screener — fundamentals-aware screening (market cap, sector), deterministic per-signal rationale, and trade levels (entry/stop/target) with risk-based sizing.

**Architecture:** Precompute once, screen on read. A fundamentals ingest fills the securities table; the engine propagates each signal's computed values into the recommendation; precompute enriches the cached report with fundamentals + technicals + rationale + levels; a screening API filters the cache instantly; the React UI becomes a filter bar + rich table + security card.

**Tech Stack:** Python 3.13, pandas, DuckDB/Parquet (BarStore), FastAPI, pytest; React 19 + Vite + TS + Tailwind + Recharts.

## Global Constraints
- **Deterministic, no LLM in the decision path** — rationale is built from signal math only.
- **TDD** — failing test first; keep the full suite green (currently 165 tests).
- **Engine stays domain-agnostic** — screening/UI logic lives in `webapp/`, not `src/barstore`.
- **All tunable criteria come from `config.yaml` `criteria:` block** — no hardcoded strategy/risk defaults in new code.
- **Prerequisite:** the fundamentals *ingest run* (Task 3) needs the EODHD All-In-One token in `.env`; all code/tests below use stub adapters and run without it.
- Run tests with `.venv/bin/python -m pytest`. Commit after each task.

---

### Task 1: `criteria:` config block (single source of truth)

**Files:**
- Modify: `config.yaml` (add `criteria:` block)
- Modify: `src/barstore/config.py` (expose `cfg.criteria`)
- Test: `tests/test_config.py`

**Interfaces:**
- Produces: `load_config(path).criteria` → `dict` with keys `momentum` `{lookback:252, skip:21, top_pct:0.2, bottom_pct:0.2}`, `ma` `{fast:10, slow:30, k:10.0}`, `mean_reversion` `{lookback:20, entry_z:2.0, k:25.0}`, `weights` `{ma_crossover:1.0, mean_reversion:1.0, momentum:1.0}`, `stop_pct:0.08`, `target_r:2.0`, `risk_per_trade:0.01`, `filters` `{min_price:5.0, min_dollar_volume:1000000}`.

- [ ] **Step 1: Write the failing test**
```python
def test_criteria_defaults_load():
    cfg = load_config("config.yaml")
    assert cfg.criteria["momentum"]["lookback"] == 252
    assert cfg.criteria["momentum"]["skip"] == 21
    assert cfg.criteria["stop_pct"] == 0.08
    assert cfg.criteria["target_r"] == 2.0
    assert cfg.criteria["risk_per_trade"] == 0.01
    assert cfg.criteria["filters"]["min_price"] == 5.0
```

- [ ] **Step 2: Run test, verify it fails** — `pytest tests/test_config.py::test_criteria_defaults_load -v` → FAIL (AttributeError: criteria).

- [ ] **Step 3: Add the block to `config.yaml`**
```yaml
criteria:
  momentum: {lookback: 252, skip: 21, top_pct: 0.2, bottom_pct: 0.2}
  ma: {fast: 10, slow: 30, k: 10.0}
  mean_reversion: {lookback: 20, entry_z: 2.0, k: 25.0}
  weights: {ma_crossover: 1.0, mean_reversion: 1.0, momentum: 1.0}
  stop_pct: 0.08
  target_r: 2.0
  risk_per_trade: 0.01
  filters: {min_price: 5.0, min_dollar_volume: 1000000}
```
Then in `config.py`, add `criteria` to the loaded config object (read `data.get("criteria", {})`, mirror how `filters`/`validation` are exposed).

- [ ] **Step 4: Run test, verify it passes.**

- [ ] **Step 5: Commit** — `git commit -m "feat: criteria config block (single source of truth for tunables)"`

---

### Task 2: Fundamentals in the securities schema + adapter

**Files:**
- Modify: `src/barstore/store/schema.py` (extend `SECURITIES_COLUMNS`)
- Modify: `src/barstore/adapters/eodhd.py` (`fetch_metadata` returns market_cap, shares_outstanding)
- Modify: `webapp/backend/demo_data.py` + `scripts/ingest_full.py` (write the new columns)
- Test: `tests/test_schema.py`, `tests/test_eodhd_adapter.py`

**Interfaces:**
- Produces: `SECURITIES_COLUMNS` includes `market_cap`, `shares_outstanding`. `EODHDAdapter.fetch_metadata(sym)` dict gains `market_cap: float`, `shares_outstanding: float` (0.0 when unavailable / degraded).

- [ ] **Step 1: Write failing tests**
```python
# test_schema.py
def test_securities_schema_has_fundamentals():
    from barstore.store import schema
    assert "market_cap" in schema.SECURITIES_COLUMNS
    assert "shares_outstanding" in schema.SECURITIES_COLUMNS

# test_eodhd_adapter.py — stub http_get returning General+Highlights+SharesStats
def test_fetch_metadata_includes_market_cap():
    adapter = EODHDAdapter("tok", http_get=_stub_fundamentals)
    m = adapter.fetch_metadata("AAPL")
    assert m["market_cap"] == 2_800_000_000_000.0
    assert m["shares_outstanding"] == 24_600_000_000.0
```

- [ ] **Step 2: Run tests, verify they fail.**

- [ ] **Step 3: Implement**
- `schema.py`: append `"market_cap", "shares_outstanding"` to `SECURITIES_COLUMNS`.
- `eodhd.py` `fetch_metadata`: on success read `Highlights.MarketCapitalization` and `SharesStats.SharesOutstanding`; add to the returned dict (float, default 0.0). On the 403/404 degrade path add `"market_cap": 0.0, "shares_outstanding": 0.0`.
- `demo_data.py`: add `market_cap` (fabricate, e.g. `start_price * 1e9`) and `shares_outstanding` to each securities row.
- `ingest_full.py` `fetch_ticker`: include `market_cap`/`shares_outstanding` from `meta` (they exist only when `fetch_fundamentals=True`; else 0.0).

- [ ] **Step 4: Run tests + full suite, verify green** (existing securities writes must still pass now that columns changed — update any fixtures that build securities frames).

- [ ] **Step 5: Commit** — `git commit -m "feat: fundamentals columns (market_cap, shares_outstanding) in securities + adapter"`

---

### Task 3: Fundamentals ingest pass (script)

**Files:**
- Create: `scripts/ingest_fundamentals.py`
- Test: `tests/test_ingest_fundamentals.py`

**Interfaces:**
- Consumes: `EODHDAdapter.fetch_metadata`, `BarStore` securities table.
- Produces: `update_fundamentals(store, adapter, tickers, *, sleep_s=0.0) -> int` — updates the securities table's `sector/industry/market_cap/shares_outstanding` for the given tickers, returns count updated. Preserves validation (does not call `set_meta`).

- [ ] **Step 1: Write the failing test**
```python
def test_update_fundamentals_fills_securities(tmp_path):
    store = _validated_store_with_securities(tmp_path, ["AAA", "BBB"])  # market_cap 0 initially
    import ingest_fundamentals
    n = ingest_fundamentals.update_fundamentals(store, StubFundAdapter(), ["AAA", "BBB"], sleep_s=0.0)
    assert n == 2
    sec = store._read_table("securities").set_index("ticker")
    assert sec.loc["AAA", "market_cap"] > 0
    assert sec.loc["AAA", "sector"] != ""
    assert store.store_meta()["last_validated_at"] is not None  # still usable
```

- [ ] **Step 2: Run test, verify it fails.**

- [ ] **Step 3: Implement `update_fundamentals`** — read securities df, for each ticker call `adapter.fetch_metadata`, set `sector/industry/market_cap/shares_outstanding` on the row (only overwrite when non-empty/non-zero), `store.write_securities(df)`. `main()` wires the real `EODHDAdapter` (token from env) + reads all tickers from the store; logs progress like `ingest_full`.

- [ ] **Step 4: Run test + full suite, verify green.**

- [ ] **Step 5: Commit** — `git commit -m "feat: fundamentals ingest pass (update_fundamentals)"`

> **RUN GATE (needs All-In-One token):** After this task, once the token is in `.env`, run `BARSTORE_DATA_DIR=./data .venv/bin/python scripts/ingest_fundamentals.py` to populate market cap + sector on the real store. Code/tests above do not require it.

---

### Task 4: Momentum → 12-1 convention

**Files:**
- Modify: `src/barstore/strategy/baselines/momentum.py`
- Modify: `webapp/backend/service.py` (STRATEGY_CATALOG momentum params from criteria)
- Test: `tests/test_momentum.py`

**Interfaces:**
- Consumes: criteria `momentum.skip`.
- Produces: `Momentum(lookback=252, top_pct=0.2, bottom_pct=0.2, skip=21)` — return measured over `closes[-(lookback+1)] .. closes[-(skip+1)]` (skips the most recent `skip` bars).

- [ ] **Step 1: Write the failing test**
```python
def test_momentum_skips_recent_bars():
    # 260 rising closes then a sharp recent drop in the last 21 bars.
    # 12-1 momentum should still read positive (it ignores the last 21 days).
    closes = list(range(100, 360)) + [200]*0  # 260 rising
    closes = closes[:239] + [c*0.7 for c in closes[239:]]  # crash last 21
    h = _history_from_closes(closes)
    sig = Momentum(lookback=252, skip=21).signal_for  # via generate over one ticker
    ...
    assert result_return_uses_index(-(252+1), -(21+1))
```

- [ ] **Step 2: Run test, verify it fails.**

- [ ] **Step 3: Implement** — add `skip` param; change the return window to `window.iloc[-1]` → use `closes.iloc[-(skip+1)]` as the "recent" endpoint and `closes.iloc[-(lookback+1)]` as the start; require `len(closes) >= lookback + 1`. Update `service.py` STRATEGY_CATALOG momentum defaults + description to reflect 12-1, sourced from `cfg.criteria`.

- [ ] **Step 4: Run test + full suite green.**

- [ ] **Step 5: Commit** — `git commit -m "feat: momentum uses 12-1 convention (skip-month)"`

---

### Task 5: Propagate signal rules into the recommendation

**Files:**
- Modify: `src/barstore/ranking/score.py` (`RankedScore` gains `rules`)
- Modify: `src/barstore/ranking/ranker.py` (collect per-strategy rules)
- Modify: `src/barstore/report/recommendation.py` (`Recommendation` gains `rules`)
- Modify: `src/barstore/report/builder.py` (pass `rules` through)
- Test: `tests/test_ranker.py`, `tests/test_report_builder.py`

**Interfaces:**
- Produces: `RankedScore.rules: dict[str, dict]` (strategy → its Signal.rules). `Recommendation.rules: dict` same. `DailyReport.to_dict()` includes `rules` per rec.

- [ ] **Step 1: Write failing tests** — after ranking, `ranked[0].rules["ma_crossover"]` contains `spread_pct`; after `build()`, `report.recommendations[0].rules` is non-empty and appears in `to_dict()`.

- [ ] **Step 2: Run, verify fail.**

- [ ] **Step 3: Implement** — in `Ranker.rank`, while building the matrix also capture `rules[ticker][strat.name] = sig.rules`; put it on each `RankedScore`. In `builder.build`, copy `r.rules` onto the `Recommendation`. Add `rules: dict = field(default_factory=dict)` to both dataclasses; include in `asdict`.

- [ ] **Step 4: Run tests + full suite green.**

- [ ] **Step 5: Commit** — `git commit -m "feat: thread per-strategy signal rules into recommendations"`

---

### Task 6: Rationale builder (deterministic evidence)

**Files:**
- Create: `src/barstore/report/rationale.py`
- Test: `tests/test_rationale.py`

**Interfaces:**
- Consumes: a recommendation's `rules`, `contributions`, `direction`, per-strategy signed conviction.
- Produces: `build_rationale(rules: dict, contributions: dict, direction: str) -> dict` → `{"lines": [str,...], "synthesis": str}`.

- [ ] **Step 1: Write failing tests**
```python
def test_rationale_momentum_line():
    rules = {"momentum": {"return": 0.34, "rank_pct": 0.92},
             "ma_crossover": {"spread_pct": 4.2},
             "mean_reversion": {"z": -0.3}}
    contribs = {"momentum": 100.0, "ma_crossover": 64.0, "mean_reversion": 0.0}
    out = build_rationale(rules, contribs, "BUY")
    assert any("top 8%" in l and "+34" in l for l in out["lines"])   # 1-rank_pct
    assert any("4.2% above" in l for l in out["lines"])
    assert "momentum" in out["synthesis"].lower()
```

- [ ] **Step 2: Run, verify fail.**

- [ ] **Step 3: Implement** — per-strategy templates (momentum uses `rank_pct`→percentile and `return`; ma uses `spread_pct`; mean_reversion uses `z`), strength label from |contribution| (strong ≥70 / moderate ≥40 / weak), and a synthesis naming the top-1/2 contributing strategies + trade character. Exact wording per spec's rationale table.

- [ ] **Step 4: Run tests + full suite green.**

- [ ] **Step 5: Commit** — `git commit -m "feat: deterministic rationale builder"`

---

### Task 7: Trade levels + risk-based sizing

**Files:**
- Modify: `src/barstore/report/recommendation.py` (`Recommendation` gains `target`, `risk_per_share`, `suggested_shares`)
- Modify: `src/barstore/report/builder.py` (compute target + risk-based size)
- Test: `tests/test_report_builder.py`

**Interfaces:**
- Consumes: criteria `stop_pct`, `target_r`, `risk_per_trade`; `account_value`.
- Produces: for a sized BUY — `target = entry + target_r*(entry-stop)`; `risk_per_share = entry-stop`; `suggested_shares = floor(account_value*risk_per_trade / risk_per_share)`; `suggested_dollars = suggested_shares*entry`. `to_dict()` includes them.

- [ ] **Step 1: Write failing test**
```python
def test_target_and_risk_sizing():
    # entry 100, stop_pct 0.08 -> stop 92, risk/sh 8; target_r 2 -> target 116
    # account 100k, risk 1% -> $1000/8 = 125 shares -> $12,500
    rec = _build_one_buy(entry=100.0, stop_pct=0.08, target_r=2.0,
                         account_value=100000.0, risk_per_trade=0.01)
    assert rec.target == pytest.approx(116.0)
    assert rec.risk_per_share == pytest.approx(8.0)
    assert rec.suggested_shares == 125
    assert rec.suggested_dollars == pytest.approx(12500.0)
```

- [ ] **Step 2: Run, verify fail.**

- [ ] **Step 3: Implement** — `ReportBuilder.__init__` takes `target_r`, `risk_per_trade` (from criteria via service). In `build`, for sized BUYs compute target/risk/shares/dollars as above; leave `None`/0 for non-actionable. Add the fields to `Recommendation` + `asdict`.

- [ ] **Step 4: Run tests + full suite green.**

- [ ] **Step 5: Commit** — `git commit -m "feat: entry/stop/target levels + risk-based position sizing"`

---

### Task 8: Technicals + precompute enrichment

**Files:**
- Create: `webapp/backend/enrich.py` (technicals: 52w range, 20d vol)
- Modify: `webapp/backend/service.py` (`_compute_today` enriches each rec; `_ensemble_builder` reads criteria; wire rationale)
- Test: `webapp/backend/tests/test_enrich.py`, extend `test_service.py`

**Interfaces:**
- Consumes: store history, securities fundamentals, `build_rationale`.
- Produces: each rec in `today()`/precompute output gains `market_cap`, `shares_outstanding`, `sector`, `industry`, `dollar_volume`, `week52_high`, `week52_low`, `week52_pos` (0–1), `volatility_20d`, `rationale` (`{lines,synthesis}`).

- [ ] **Step 1: Write failing test** — `svc.today(...)` (or precompute) recs contain `market_cap`, `week52_pos` in [0,1], `volatility_20d` ≥ 0, and `rationale["lines"]` non-empty for a BUY. (Uses demo store, which now has fabricated fundamentals from Task 2.)

- [ ] **Step 2: Run, verify fail.**

- [ ] **Step 3: Implement** — `enrich.py`: `technicals(history_df) -> dict` (52w high/low from last 252 bars, position, stdev of 20d returns). In `_compute_today`, after building recs, pull securities metadata (market_cap/sector/etc.), compute technicals from `store.history(bounded)`, and attach `build_rationale(rec.rules, rec.contributions, rec.direction)`. Keep it inside the precompute path (batch), not per request.

- [ ] **Step 4: Run tests + full suite green.**

- [ ] **Step 5: Commit** — `git commit -m "feat: technicals + precompute enrichment (fundamentals/52w/vol/rationale)"`

---

### Task 9: Screening API

**Files:**
- Modify: `webapp/backend/service.py` (`screen_leads(...)`)
- Modify: `webapp/backend/app.py` (`GET /api/leads`, `GET /api/sectors`)
- Test: `webapp/backend/tests/test_service.py`, `test_app.py`

**Interfaces:**
- Consumes: the cached enriched report.
- Produces: `EngineService.screen_leads(as_of=None, mcap_min=None, mcap_max=None, sectors=None, direction="all", min_score=0.0, min_price=0.0, min_dollar_volume=0.0) -> {"as_of","match_count","leads":[...]}`. `sectors_list() -> list[str]`.

- [ ] **Step 1: Write failing tests**
```python
def test_screen_by_direction_and_score(svc_with_cache):
    r = svc.screen_leads(direction="buy", min_score=50)
    assert all(x["direction"] == "BUY" for x in r["leads"])
    assert r["match_count"] == len(r["leads"])

def test_screen_by_market_cap(svc_with_cache):
    r = svc.screen_leads(mcap_min=1e10)   # >$10B
    assert all(x["market_cap"] >= 1e10 for x in r["leads"])
```
Plus TestClient: `GET /api/leads?direction=buy&min_score=50` → 200; `GET /api/sectors` → list.

- [ ] **Step 2: Run, verify fail.**

- [ ] **Step 3: Implement** — `screen_leads` loads the cached report (fallback: compute), applies AND filters over the enriched recs (score normalized 0–100 = `clamp(abs(score)/n_strategies)`), returns filtered + count. Null market_cap excluded when an mcap filter is set. Routes wrap it; `direction`/`sectors` parsed from query.

- [ ] **Step 4: Run tests + full suite green.**

- [ ] **Step 5: Commit** — `git commit -m "feat: screening API (/api/leads, /api/sectors)"`

---

### Task 10: Professional UI — filter bar, table, security card

**Files:**
- Create: `webapp/frontend/src/components/FilterBar.tsx`, `SecurityCard.tsx`
- Modify: `webapp/frontend/src/pages/Today.tsx` (screener), `src/lib/api.ts` (leads/sectors types + calls)
- Test: `webapp/frontend/tests/leads.spec.ts` (Playwright)

**Interfaces:**
- Consumes: `GET /api/leads`, `GET /api/sectors`.
- Produces: the redesigned Today screener.

- [ ] **Step 1: Add API client methods + types** — `api.leads(filters)`, `api.sectors()`; `Lead` type mirroring the enriched rec (market_cap, sector, score 0–100, drivers, rationale{lines,synthesis}, levels{entry,stop,target,risk_per_share,suggested_shares,suggested_dollars}, week52*, volatility_20d).

- [ ] **Step 2: Build `FilterBar.tsx`** — market-cap presets + from/to, sector multi-select (from `api.sectors()`), direction toggle, min-score slider, min price/$vol; emits a filters object; shows match count + Reset. Values map to `api.leads` params.

- [ ] **Step 3: Rebuild the leads table in `Today.tsx`** — columns `# · Ticker/Name · Sector · Mkt Cap · Dir · Score · Price · Drivers · Recent · Stop`; formatted market cap (T/B/M); sortable; row click selects. Drivers cell from `rationale`/contributions. Wire `FilterBar` → `api.leads` → table (instant, cache-backed).

- [ ] **Step 4: Build `SecurityCard.tsx`** — Header, Snapshot (price/mktcap/shares/$vol/52w marker/vol), **Why** (rationale lines + synthesis), Contributions bars (reuse Recharts), Trade levels (Entry/Stop/Target with %, R:R, risk-based size).

- [ ] **Step 5: `npm run build`** — verify typecheck + build pass.

- [ ] **Step 6: Playwright smoke** (`leads.spec.ts`) — load page (cached), assert table renders real tickers; set market-cap preset "Large" → match count changes; open a row → card shows a rationale line and Entry/Stop/Target.

- [ ] **Step 7: Commit** — `git commit -m "feat: professional leads screener UI (filter bar, table, security card)"`

---

### Task 11: Show current criteria on the Strategies page (read-only)

**Files:**
- Modify: `webapp/backend/app.py` (`GET /api/criteria`) + `service.py`
- Modify: `webapp/frontend/src/pages/Strategies.tsx`
- Test: `test_app.py` (endpoint returns criteria)

- [ ] **Step 1: Failing test** — `GET /api/criteria` → 200 with `momentum.lookback == 252`, `target_r`, `risk_per_trade`, `filters`.
- [ ] **Step 2: Run, verify fail.**
- [ ] **Step 3: Implement** — `service.criteria()` returns `cfg.criteria` (load config in service); route exposes it; Strategies page renders a "Current criteria" panel (momentum window, MA periods, z-threshold, stop %, target R, risk %, filters).
- [ ] **Step 4: Run test + `npm run build` green.**
- [ ] **Step 5: Commit** — `git commit -m "feat: expose + display current criteria (read-only)"`

---

## Self-Review

**Spec coverage:**
- Fundamentals ingest → Tasks 2, 3. Rationale engine → Tasks 5, 6. Precompute enrich → Task 8. Screening API → Task 9. Professional UI → Task 10. Criteria/config → Tasks 1, 11. Momentum 12-1 → Task 4. Trade levels/target/risk-size → Task 7. All spec components covered.
- Error handling (null market_cap excluded from mcap filter; 422 on bad ranges) → Task 9.
- Testing (engine TDD, backend TestClient, Playwright) → present per task.

**Deferred (per spec Out of Scope):** earnings-aware leads, historical point-in-time market cap, in-app criteria *editing*, options data, trend/mean-rev refinements.

**Prerequisite gate:** Task 3 has an explicit RUN GATE — fundamentals ingest needs the All-In-One token; all tasks are code-complete and testable without it.

**Type consistency:** `Recommendation` fields (`rules`, `target`, `risk_per_share`, `suggested_shares`) defined in Tasks 5/7 and consumed by Tasks 8/9/10 under the same names; `screen_leads` params match the `/api/leads` query names; score normalization `clamp(abs(score)/n_strategies)` used consistently in Tasks 9.

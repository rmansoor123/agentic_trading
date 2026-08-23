# Real-Time Intraday Leads — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement task-by-task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Stream real-time prices for a daily watchlist and surface intraday leads
(level-cross, opening-range breakout, VWAP/momentum, volume surge) the moment they fire,
with a human-gated end-of-day purge and a permanent leads journal.

**Architecture:** A feed abstraction (ReplayFeed for off-hours dev/test, LiveFeed = EODHD
WebSocket) yields ticks into per-ticker IntradayState; four pluggable signals emit Leads
that append to a permanent journal and push to the browser via SSE. Pure domain logic in
`src/barstore/intraday/`; live service + SSE + UI in `webapp/`.

**Tech Stack:** Python 3.13 (asyncio), pandas, FastAPI + SSE, `websockets` (live feed);
React 19 + Vite + TS + Tailwind (EventSource).

## Global Constraints
- **Deterministic, no LLM in the decision path.** Signals are pure functions of tick state.
- **TDD**; keep the full suite green (currently 200 tests). Domain is tested deterministically via plain `Tick` objects / `ReplayFeed`.
- **All tunable params come from `config.yaml` `intraday:` block** — no hardcoded signal params in new code.
- **Pure domain in `src/barstore/intraday/`** (no web/asyncio infra in feed-consumers); live service in `webapp/backend/`.
- **Purge is human-gated**, deletes only `data/intraday/<date>.parquet` + memory; NEVER the EOD store, benchmark, or `data/intraday_leads.parquet`.
- Run tests: `.venv/bin/python -m pytest`. Commit after each task. Watchlist default **25**, replay speed default **60x**.

---

### Task 1: `intraday:` config block

**Files:** Modify `config.yaml`, `src/barstore/config.py`; Test `tests/test_config.py`

**Interfaces:** Produces `load_config(...).intraday` dict: `{opening_range_minutes:30, momentum_pct:0.03, volume_surge_mult:2.0, watchlist_size:25, replay_speed:60}`.

- [ ] **Step 1: failing test**
```python
def test_intraday_config_defaults():
    c = load_config("config.yaml").intraday
    assert c["opening_range_minutes"] == 30
    assert c["momentum_pct"] == 0.03
    assert c["volume_surge_mult"] == 2.0
    assert c["watchlist_size"] == 25
```
- [ ] **Step 2:** run → FAIL (no `intraday`).
- [ ] **Step 3:** add to `config.yaml`:
```yaml
intraday:
  opening_range_minutes: 30
  momentum_pct: 0.03
  volume_surge_mult: 2.0
  watchlist_size: 25
  replay_speed: 60
```
and expose `intraday` in `config.py` (mirror how `criteria` is read: `data.get("intraday", {})`).
- [ ] **Step 4:** run → PASS; full suite green.
- [ ] **Step 5:** `git commit -m "feat: intraday config block"`

---

### Task 2: Tick + feed abstraction + ReplayFeed

**Files:** Create `src/barstore/intraday/__init__.py`, `src/barstore/intraday/feed.py`; Test `tests/test_intraday_feed.py`

**Interfaces:**
- Produces: `Tick(ticker: str, ts: float, price: float, volume: float)` (dataclass; ts = epoch seconds).
- `class IntradayFeed` with `async def stream(self) -> AsyncIterator[Tick]`.
- `ReplayFeed(ticks: list[Tick], speed: float = 60.0)` — async-yields the ticks (sleeps `dt/speed` between them; speed<=0 → no sleep).
- `bars_to_ticks(bars_df, session_date) -> list[Tick]` — turns stored daily bars into a synthetic intraday tick sequence (open, high, low, close as 4 ticks spread across the session) for replay.

- [ ] **Step 1: failing test**
```python
import asyncio, pandas as pd
from barstore.intraday.feed import Tick, ReplayFeed, bars_to_ticks

def _collect(feed):
    async def go():
        return [t async for t in feed.stream()]
    return asyncio.run(go())

def test_replayfeed_yields_ticks_in_order():
    ticks = [Tick("AAA", 1.0, 10.0, 100), Tick("AAA", 2.0, 11.0, 50)]
    out = _collect(ReplayFeed(ticks, speed=0))
    assert [t.price for t in out] == [10.0, 11.0]

def test_bars_to_ticks_expands_ohlc():
    bars = pd.DataFrame([{"ticker":"AAA","date":"2020-01-02","open":10,"high":12,"low":9,"close":11,"volume":400}])
    ticks = bars_to_ticks(bars, "2020-01-02")
    assert [t.price for t in ticks] == [10.0, 12.0, 9.0, 11.0]   # o,h,l,c
    assert all(t.ticker == "AAA" for t in ticks)
```
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement. `Tick` = `@dataclass`. `IntradayFeed` = ABC with abstract async `stream`. `ReplayFeed.stream` async-yields ticks, `if speed>0: await asyncio.sleep((t.ts - prev.ts)/speed)`. `bars_to_ticks`: for each bar row, emit 4 Ticks (open,high,low,close) with ts spread across a 6.5h session (start 13:30 UTC), volume split across the 4.
- [ ] **Step 4:** run → PASS; full suite green.
- [ ] **Step 5:** `git commit -m "feat: intraday Tick + ReplayFeed + bars_to_ticks"`

---

### Task 3: IntradayState

**Files:** Create `src/barstore/intraday/state.py`; Test `tests/test_intraday_state.py`

**Interfaces:** `IntradayState(ticker, opening_range_minutes=30)` with `.update(tick: Tick)` and read-only props: `last_price`, `day_volume`, `vwap`, `session_open`, `intraday_return` (last/open-1), `or_high`/`or_low` (None until the OR window closes), `or_ready: bool`.

- [ ] **Step 1: failing test**
```python
from barstore.intraday.state import IntradayState
from barstore.intraday.feed import Tick

def test_state_vwap_and_return_and_opening_range():
    s = IntradayState("AAA", opening_range_minutes=1)  # 60s OR
    base = 1000.0
    for i,(p,v) in enumerate([(10,100),(12,100),(9,100),(11,100)]):
        s.update(Tick("AAA", base + i*30, float(p), float(v)))  # 0,30,60,90s
    assert s.last_price == 11.0
    assert s.day_volume == 400.0
    assert abs(s.vwap - (10*100+12*100+9*100+11*100)/400) < 1e-9
    assert abs(s.intraday_return - (11/10 - 1)) < 1e-9
    # OR window = first 60s -> ticks at 0,30,60s (<= 60) set OR high/low 12/9
    assert s.or_ready and s.or_high == 12.0 and s.or_low == 9.0
```
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement. Track: first tick ts = `session_open_ts` + `session_open` price; accumulate `_pv += price*vol`, `_v += vol` → vwap; `day_volume += vol`; `last_price`. Opening range: while `tick.ts - session_open_ts <= opening_range_minutes*60`, update `or_high/or_low`; once a tick exceeds it, set `or_ready=True` and freeze OR.
- [ ] **Step 4:** run → PASS; full suite green.
- [ ] **Step 5:** `git commit -m "feat: IntradayState (vwap, opening range, day volume)"`

---

### Task 4: Lead + IntradayLeadJournal

**Files:** Create `src/barstore/intraday/leads.py`; Test `tests/test_intraday_leads.py`

**Interfaces:** `Lead(ticker, ts, signal, direction, price, detail, snapshot: dict)` (dataclass; `to_row()` flattens snapshot to JSON string). `IntradayLeadJournal(path)` with `.append(lead)` and `.load() -> DataFrame` (columns: ticker, ts, signal, direction, price, detail, snapshot_json).

- [ ] **Step 1: failing test**
```python
from barstore.intraday.leads import Lead, IntradayLeadJournal

def test_journal_append_and_load(tmp_path):
    j = IntradayLeadJournal(str(tmp_path/"leads.parquet"))
    j.append(Lead("AAA", 1.0, "orb", "long", 12.0, "broke OR high", {"or_high":12.0}))
    df = j.load()
    assert len(df) == 1 and df.iloc[0]["signal"] == "orb"
    assert "12.0" in df.iloc[0]["snapshot_json"]
```
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement. `to_row()` = dict with `snapshot_json = json.dumps(snapshot)`. Journal append: load existing (or empty with columns), concat one row, `to_parquet`. `load()` returns df or empty with the 7 columns.
- [ ] **Step 4:** run → PASS; full suite green.
- [ ] **Step 5:** `git commit -m "feat: Lead + IntradayLeadJournal"`

---

### Task 5: The 4 signals + SignalEngine

**Files:** Create `src/barstore/intraday/signals.py`; Test `tests/test_intraday_signals.py`

**Interfaces:**
- `SignalContext(entry, stop, target, avg_daily_volume, params: dict)`.
- Each signal class has `check(state: IntradayState, ctx: SignalContext) -> Lead | None` and dedups internally.
- `LevelCross`, `OpeningRangeBreakout`, `VWAPMomentum`, `VolumeSurge`.
- `SignalEngine(signals)` `.on_tick(state, ctx) -> list[Lead]` (calls each signal's check after the caller has done `state.update(tick)`).

- [ ] **Step 1: failing tests** (one per signal — full code)
```python
from barstore.intraday.state import IntradayState
from barstore.intraday.feed import Tick
from barstore.intraday.signals import (LevelCross, OpeningRangeBreakout, VWAPMomentum,
                                        VolumeSurge, SignalContext, SignalEngine)

def _feed(state, seq):  # seq: list of (ts, price, vol)
    for ts,p,v in seq: state.update(Tick(state.ticker, ts, float(p), float(v)))

def test_opening_range_breakout_fires_once_long():
    s = IntradayState("AAA", opening_range_minutes=1)
    ctx = SignalContext(None, None, None, 0.0, {})
    sig = OpeningRangeBreakout()
    _feed(s, [(0,10,100),(30,12,100),(60,11,100)])   # OR high=12 (0..60s)
    assert sig.check(s, ctx) is None                  # not broken yet
    _feed(s, [(90,12.5,100)]); lead = sig.check(s, ctx)
    assert lead and lead.signal=="orb" and lead.direction=="long"
    _feed(s, [(120,13,100)]); assert sig.check(s, ctx) is None  # dedup: once per side

def test_level_cross_target_and_stop():
    s = IntradayState("AAA"); ctx = SignalContext(entry=10.0, stop=9.0, target=12.0, avg_daily_volume=0.0, params={})
    sig = LevelCross()
    _feed(s, [(0,11,100)]); assert sig.check(s, ctx) is None
    _feed(s, [(1,12.1,100)]); lead=sig.check(s,ctx); assert lead and "target" in lead.detail.lower()
    _feed(s, [(2,8.9,100)]);  lead=sig.check(s,ctx); assert lead and "stop" in lead.detail.lower()

def test_vwap_reclaim_fires():
    s = IntradayState("AAA"); ctx = SignalContext(None,None,None,0.0,{"momentum_pct":0.03}); sig=VWAPMomentum()
    _feed(s, [(0,10,100),(1,9,100)])   # below vwap
    sig.check(s,ctx)
    _feed(s, [(2,11,100)]); lead=sig.check(s,ctx)   # reclaim vwap
    assert lead and "vwap" in lead.detail.lower()

def test_volume_surge_fires_over_pace():
    s = IntradayState("AAA"); ctx=SignalContext(None,None,None, avg_daily_volume=1000.0, params={"volume_surge_mult":2.0}); sig=VolumeSurge()
    _feed(s, [(0,10,3000)])   # 3000 already > 2x expected early pace
    assert sig.check(s,ctx) is not None
```
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement each. **OpeningRangeBreakout:** when `state.or_ready` and not yet fired for a side, if `last_price > or_high` → long lead; `< or_low` → short; set fired flag per side. **LevelCross:** track which of entry/stop/target already fired; fire when price crosses each (target: price>=target; stop: price<=stop; entry: price near/crosses entry). **VWAPMomentum:** track prior side vs vwap; fire on flip (below→above "reclaim", above→below "lost"), or when `abs(intraday_return) >= params["momentum_pct"]` (once). **VolumeSurge:** expected pace = `avg_daily_volume * elapsed_fraction` (fraction of 6.5h session elapsed; guard tiny early fractions with a floor); fire when `day_volume >= mult * max(expected, avg_daily_volume*0.05)`; once/day. Each `Lead.detail` is plain language with numbers; `snapshot` includes relevant state.
- [ ] **Step 4:** run → PASS; full suite green.
- [ ] **Step 5:** `git commit -m "feat: 4 intraday signals + SignalEngine"`

---

### Task 6: LiveFeed (EODHD WebSocket)

**Files:** Modify `src/barstore/intraday/feed.py`; `pyproject.toml` (add `websockets` to `web` extra); Test `tests/test_intraday_livefeed.py`

**Interfaces:** `LiveFeed(api_token, symbols: list[str], url=...)` implements `IntradayFeed`; `parse_message(raw: str) -> Tick | None` (static) maps EODHD WS JSON `{"s":"AAPL","p":187.4,"v":100,"t":1690000000000}` → Tick (ts = t/1000). `stream()` connects, subscribes, yields parsed ticks; auto-reconnect with backoff. (Live socket itself is only verifiable during market hours — this task tests `parse_message` only.)

- [ ] **Step 1: failing test**
```python
from barstore.intraday.feed import LiveFeed
def test_parse_message_maps_fields():
    t = LiveFeed.parse_message('{"s":"AAPL","p":187.4,"v":100,"t":1690000000000}')
    assert t.ticker=="AAPL" and t.price==187.4 and t.volume==100.0 and t.ts==1690000000.0
def test_parse_message_ignores_non_trade():
    assert LiveFeed.parse_message('{"status_code":200,"message":"Authorized"}') is None
```
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** add `websockets>=12` to `[project.optional-dependencies] web`; `pip install websockets`. Implement `parse_message` (staticmethod, returns None when no `p`/`s`). Implement `stream()` with `websockets.connect`, send subscribe `{"action":"subscribe","symbols":",".join(symbols)}`, loop `async for raw in ws: t=parse_message(raw); if t: yield t`, wrap in try/except with `await asyncio.sleep(backoff)` reconnect.
- [ ] **Step 4:** run → PASS (parse tests); full suite green.
- [ ] **Step 5:** `git commit -m "feat: LiveFeed EODHD WebSocket (parse tested; live verified at market hours)"`

---

### Task 7: IntradayService

**Files:** Create `webapp/backend/intraday_service.py`; Test `webapp/backend/tests/test_intraday_service.py`

**Interfaces:** `IntradayService(data_dir)`:
- `async start(source: str, watchlist: list[str] | None = None)` — build feed (ReplayFeed from recent stored bars, or LiveFeed), seed watchlist from the cached daily report top-N BUYs if None, launch the consume task.
- `async stop()`, `status() -> dict`, `set_watchlist(add=[], remove=[])`, `todays_leads() -> list[dict]`, `purge_today() -> dict`, `subscribe() -> asyncio.Queue` / `unsubscribe(q)`.
- Consume loop: `state.update(tick)` → `engine.on_tick(state, ctx)` → each lead: journal.append + publish `{"type":"lead",...}` to all queues + update price + publish `{"type":"price",...}`.

- [ ] **Step 1: failing test** (deterministic via replay of demo store)
```python
import asyncio, pytest
from demo_data import generate_demo_store
from intraday_service import IntradayService

def test_replay_run_produces_leads_and_purge(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    svc = IntradayService(str(tmp_path))
    async def go():
        await svc.start(source="replay", watchlist=["AAPL","MSFT"])
        await asyncio.sleep(0.5)                 # replay at high speed
        await svc.stop()
    asyncio.run(go())
    assert svc.status()["watchlist"] == ["AAPL","MSFT"]
    # leads journal exists; purge removes the day buffer but keeps the journal
    before = len(svc.todays_leads())
    res = svc.purge_today()
    assert res["purged"] is True
    assert len(IntradayService(str(tmp_path)).todays_leads()) == before  # journal persists
```
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement. ReplayFeed source: build ticks via `bars_to_ticks` over the last ~2 sessions of the watchlist tickers from the store, `speed=cfg.intraday["replay_speed"]` (use a high speed / 0 for tests). Watchlist seed: read `_load_cached_report` top-N BUY tickers. Build `SignalContext` per ticker from the daily report levels + `store.dollar_volume`/avg volume. Consume task = `asyncio.create_task`. Purge: delete `data/intraday/<date>.parquet` if present, clear state; journal untouched.
- [ ] **Step 4:** run → PASS; full suite green.
- [ ] **Step 5:** `git commit -m "feat: IntradayService (lifecycle, replay, signals, purge, SSE pub/sub)"`

---

### Task 8: API routes (+ SSE)

**Files:** Modify `webapp/backend/app.py`; Test `webapp/backend/tests/test_intraday_api.py`

**Interfaces:** `POST /api/intraday/start` `{source, watchlist?}`, `POST /api/intraday/stop`, `GET /api/intraday/status`, `GET/POST /api/intraday/watchlist`, `GET /api/intraday/leads`, `POST /api/intraday/purge`, `GET /api/intraday/stream` (SSE `StreamingResponse`, media_type `text/event-stream`). One module-level `IntradayService` bound to the app's data_dir.

- [ ] **Step 1: failing test**
```python
from fastapi.testclient import TestClient
from demo_data import generate_demo_store
from app import create_app
def test_intraday_endpoints(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    c = TestClient(create_app(str(tmp_path)))
    assert c.post("/api/intraday/start", json={"source":"replay","watchlist":["AAPL"]}).status_code==200
    assert c.get("/api/intraday/status").json()["running"] in (True, False)
    assert c.post("/api/intraday/stop").status_code==200
    assert isinstance(c.get("/api/intraday/leads").json(), list)
    assert c.post("/api/intraday/purge").status_code==200
```
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement routes delegating to a `create_app`-scoped `IntradayService`. `start` runs `await svc.start(...)`. `stream` returns `StreamingResponse(event_gen(), media_type="text/event-stream")` where `event_gen` drains a subscribed queue yielding `f"data: {json.dumps(evt)}\n\n"`. `watchlist` POST body `{add:[],remove:[]}`.
- [ ] **Step 4:** run → PASS; full suite green.
- [ ] **Step 5:** `git commit -m "feat: intraday API + SSE stream"`

---

### Task 9: Live UI page

**Files:** Create `webapp/frontend/src/pages/Live.tsx`; Modify `src/lib/api.ts`, `src/App.tsx` (route), `src/components/Layout.tsx` (nav); Test `webapp/frontend/tests/live.spec.ts` (Playwright)

**Interfaces:** Consumes the `/api/intraday/*` endpoints + `EventSource('/api/intraday/stream')`.

- [ ] **Step 1: api client** — add `intraday` methods (start/stop/status/watchlist/leads/purge) to `api.ts` with types (`IntradayStatus`, `IntradayLead`).
- [ ] **Step 2: Live.tsx** — control bar (Start/Stop, source toggle Replay/Live, status pill); watchlist panel (live price/%chg/VWAP/day-vol, add/remove); live leads feed (reverse-chron, signal badge + detail); Purge button (confirm). Open `EventSource` on mount when running: `lead` events prepend to feed, `price` events update watchlist rows; close on stop/unmount.
- [ ] **Step 3: wire nav** — add `Live` route in `App.tsx` and a sidebar link in `Layout.tsx`.
- [ ] **Step 4: build** — `cd webapp/frontend && npm run build` → typecheck + build pass.
- [ ] **Step 5: Playwright smoke** (`live.spec.ts`, replay mode — runs any time): load `/live` → Start (replay) → assert watchlist shows a ticker → wait for a lead row to appear in the feed → Purge → assert confirmation.
- [ ] **Step 6:** `git commit -m "feat: Live intraday leads page (SSE)"`

---

## Self-Review

**Spec coverage:** Feed abstraction → T2 (+T6 live). IntradayState → T3. 4 signals → T5. Leads journal → T4. Live service + SSE pub/sub → T7,T8. UI → T9. Storage/purge (human-gated, journal permanent) → T7 (`purge_today`) + T8/T9. Config `intraday:` → T1. Watchlist auto-seed + manual override → T7 (seed) + T8/T9 (override). All spec components covered.

**Deferred (spec Out of Scope):** intraday outcome evaluator (v2), >50 symbols/multi-connection, auto market-hours scheduling.

**Live-verification note:** T6 tests `parse_message` only; the live WebSocket is confirmed during a weekday market session. Everything else is verified now via ReplayFeed.

**Type consistency:** `Tick(ticker,ts,price,volume)`, `IntradayState` props (`last_price,day_volume,vwap,session_open,intraday_return,or_high,or_low,or_ready`), `Lead(ticker,ts,signal,direction,price,detail,snapshot)`, `SignalContext(entry,stop,target,avg_daily_volume,params)`, `SignalEngine.on_tick`, `IntradayService` methods — all defined in earlier tasks and consumed under the same names in later tasks.

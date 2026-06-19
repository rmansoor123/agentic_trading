# Daily Recommendation Report Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the daily recommendation report — a structured `DailyReport` of ranked, risk-sized, stop-bearing recommendations with a templated summary, assembled by an orchestrator and rendered to text/JSON.

**Architecture:** `ReportBuilder.build(as_of, ...)` runs Ranker → risk sizing/stops → drawdown check, producing a `DailyReport` dataclass; `render_text` and `to_dict` are thin views. The breaker suppresses new BUYs when tripped.

**Tech Stack:** Python 3.12+ · pandas (via BarStore) · pytest. Reuses ranking/risk/data layers.

See spec: `docs/superpowers/specs/2026-06-19-daily-report-design.md`.

---

## File Structure

```
src/barstore/report/
  __init__.py
  recommendation.py    # Recommendation + DailyReport (+ to_dict)
  summary.py           # build_summary()
  builder.py           # ReportBuilder (orchestrator)
  render.py            # render_text()
tests/
  test_recommendation.py  test_summary.py  test_report_builder.py  test_render.py
```

---

## Task 1: Recommendation + DailyReport + scaffold

**Files:**
- Create: `src/barstore/report/__init__.py` (empty)
- Create: `src/barstore/report/recommendation.py`
- Test: `tests/test_recommendation.py`

- [ ] **Step 1: Create the empty package file**

```bash
mkdir -p src/barstore/report
touch src/barstore/report/__init__.py
```

- [ ] **Step 2: Write the failing test**

```python
# tests/test_recommendation.py
from barstore.report.recommendation import Recommendation, DailyReport


def _rec():
    return Recommendation(ticker="AAA", direction="BUY", rank=1, score=80.0,
                          contributions={"ma_crossover": 80.0}, current_price=14.0,
                          suggested_weight=1.0, suggested_dollars=100000.0,
                          stop=12.88, recent_return=0.0)


def test_recommendation_fields():
    r = _rec()
    assert r.ticker == "AAA" and r.direction == "BUY"
    assert r.suggested_dollars == 100000.0
    assert r.stop == 12.88


def test_daily_report_to_dict_round_trips():
    rep = DailyReport(as_of="2020-01-05", summary="1 new buy, 0 exits; portfolio risk within limits.",
                      risk_status="within limits", survivorship_biased=True,
                      recommendations=[_rec()])
    d = rep.to_dict()
    assert d["as_of"] == "2020-01-05"
    assert d["survivorship_biased"] is True
    assert d["recommendations"][0]["ticker"] == "AAA"
    assert d["recommendations"][0]["contributions"]["ma_crossover"] == 80.0
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/test_recommendation.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 4: Write minimal implementation**

```python
# src/barstore/report/recommendation.py
from dataclasses import dataclass, asdict


@dataclass
class Recommendation:
    ticker: str
    direction: str
    rank: int
    score: float
    contributions: dict          # strategy -> contribution (traceability)
    current_price: float
    suggested_weight: float
    suggested_dollars: float
    stop: float | None
    recent_return: float


@dataclass
class DailyReport:
    as_of: str
    summary: str
    risk_status: str             # "within limits" | "breached"
    survivorship_biased: bool
    recommendations: list

    def to_dict(self) -> dict:
        return {
            "as_of": self.as_of,
            "summary": self.summary,
            "risk_status": self.risk_status,
            "survivorship_biased": self.survivorship_biased,
            "recommendations": [asdict(r) for r in self.recommendations],
        }
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/test_recommendation.py -q`
Expected: PASS (both).

- [ ] **Step 6: Commit**

```bash
git add src/barstore/report/__init__.py src/barstore/report/recommendation.py tests/test_recommendation.py
git commit -m "feat: Recommendation + DailyReport types"
```

---

## Task 2: Templated summary

**Files:**
- Create: `src/barstore/report/summary.py`
- Test: `tests/test_summary.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_summary.py
from barstore.report.summary import build_summary


def test_plural_summary():
    assert build_summary(3, 1, False) == "3 new buys, 1 exit; portfolio risk within limits."


def test_singular_summary():
    assert build_summary(1, 0, False) == "1 new buy, 0 exits; portfolio risk within limits."


def test_breached_summary():
    assert build_summary(0, 0, True, -0.22) == "⚠️ RISK LIMIT BREACHED (drawdown -22%) — no new buys."
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_summary.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/report/summary.py
def build_summary(new_buys: int, exits: int, breached: bool, drawdown: float = 0.0) -> str:
    if breached:
        return f"⚠️ RISK LIMIT BREACHED (drawdown {drawdown:.0%}) — no new buys."
    buys_word = "buy" if new_buys == 1 else "buys"
    exits_word = "exit" if exits == 1 else "exits"
    return f"{new_buys} new {buys_word}, {exits} {exits_word}; portfolio risk within limits."
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_summary.py -q`
Expected: PASS (all three).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/report/summary.py tests/test_summary.py
git commit -m "feat: templated report summary line"
```

---

## Task 3: ReportBuilder orchestrator

**Files:**
- Create: `src/barstore/report/builder.py`
- Test: `tests/test_report_builder.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_report_builder.py
import pandas as pd
from barstore.store.barstore import BarStore
from barstore.strategy.runner import StrategyRunner
from barstore.strategy.baselines.ma_crossover import MACrossover
from barstore.ranking.combiner import WeightedEnsemble
from barstore.ranking.ranker import Ranker
from barstore.risk.sizing import FixedFractional
from barstore.risk.constructor import RiskManagedConstructor
from barstore.report.builder import ReportBuilder


def _store(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_bars(pd.DataFrame([
        {"ticker": "AAA", "date": f"2020-01-{i+1:02d}", "open": c, "high": c, "low": c,
         "close": c, "volume": 100000, "source": "eodhd", "ingested_at": "t"}
        for i, c in enumerate([10, 11, 12, 13, 14])
    ]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.write_securities(pd.DataFrame([
        {"ticker": "AAA", "name": "A", "exchange": "NASDAQ", "type": "common", "sector": "Tech",
         "industry": "SW", "first_date": "2020-01-01", "last_date": "2020-01-05", "is_active": True},
    ]))
    store.set_meta(universe_asof="2020-01-05", history_range="2020", vendor="eodhd")
    store.mark_validated("t")
    return store


def _builder(store, **kw):
    runner = StrategyRunner(store, lookback=10)
    ranker = Ranker(runner, [MACrossover(fast=2, slow=4, k=10.0)], WeightedEnsemble(),
                    {"ma_crossover": 1.0})
    risk = RiskManagedConstructor(store, FixedFractional(), max_position=1.0, max_total=1.0)
    return ReportBuilder(store, ranker, risk, account_value=100000.0, stop_pct=0.08, **kw)


def test_build_normal_day(tmp_path):
    store = _store(tmp_path)
    report = _builder(store).build(as_of="2020-01-05", current_holdings=[])
    assert report.risk_status == "within limits"
    assert report.survivorship_biased is True
    rec = report.recommendations[0]
    assert rec.ticker == "AAA" and rec.direction == "BUY" and rec.rank == 1
    assert abs(rec.score - 80.0) < 1e-9
    assert abs(rec.suggested_weight - 1.0) < 1e-9
    assert abs(rec.suggested_dollars - 100000.0) < 1e-9
    assert abs(rec.stop - 14.0 * 0.92) < 1e-9       # price 14 * (1 - 0.08)
    assert report.summary == "1 new buy, 0 exits; portfolio risk within limits."


def test_holdings_diff_counts_exit(tmp_path):
    store = _store(tmp_path)
    report = _builder(store).build(as_of="2020-01-05", current_holdings=["ZZZ"])
    # AAA is a new buy; held ZZZ is not recommended -> exit
    assert report.summary == "1 new buy, 1 exit; portfolio risk within limits."


def test_drawdown_breach_suppresses_buys(tmp_path):
    store = _store(tmp_path)
    report = _builder(store, max_drawdown=0.2).build(
        as_of="2020-01-05", current_holdings=[], equity_curve=[100.0, 70.0])
    assert report.risk_status == "breached"
    assert "RISK LIMIT BREACHED" in report.summary
    assert all(r.suggested_weight == 0.0 for r in report.recommendations)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_report_builder.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/report/builder.py
from ..risk.stops import stop_level
from ..risk.drawdown import DrawdownBreaker
from ..strategy.signal import Signal, Direction
from .recommendation import Recommendation, DailyReport
from .summary import build_summary

_EARLY = "1900-01-01"


class ReportBuilder:
    def __init__(self, store, ranker, risk_constructor, account_value: float,
                 stop_pct: float = 0.08, max_drawdown: float = 0.2, recent_window: int = 5):
        self.store = store
        self.ranker = ranker
        self.risk = risk_constructor
        self.account_value = account_value
        self.stop_pct = stop_pct
        self.breaker = DrawdownBreaker(max_drawdown)
        self.recent_window = recent_window

    def _history(self, ticker, as_of):
        return self.store.history(ticker, _EARLY, as_of, as_of).sort_values("date")

    def _price(self, ticker, as_of) -> float:
        h = self._history(ticker, as_of)
        return float(h.iloc[-1]["close"]) if len(h) else 0.0

    def _recent_return(self, ticker, as_of) -> float:
        closes = self._history(ticker, as_of)["close"].tolist()
        if len(closes) <= self.recent_window:
            return 0.0
        old = closes[-1 - self.recent_window]
        return closes[-1] / old - 1.0 if old else 0.0

    def build(self, as_of: str, current_holdings=None, equity_curve=None) -> DailyReport:
        current_holdings = set(current_holdings or [])
        equity_curve = list(equity_curve or [])
        ranked = self.ranker.rank(as_of)
        breached = self.breaker.should_halt(equity_curve) if equity_curve else False

        buys = [r for r in ranked if r.direction == Direction.BUY]
        weights = {}
        if not breached and buys:
            signals = [Signal(r.ticker, Direction.BUY, max(0, int(round(r.score))), {}, "ranked", as_of)
                       for r in buys]
            weights = self.risk.target_weights(signals)

        recs = []
        for r in ranked:
            w = weights.get(r.ticker, 0.0)
            price = self._price(r.ticker, as_of)
            stop = stop_level(price, self.stop_pct) if (r.direction == Direction.BUY and w > 0) else None
            recs.append(Recommendation(
                ticker=r.ticker, direction=r.direction, rank=r.rank, score=r.score,
                contributions=r.contributions, current_price=price,
                suggested_weight=w, suggested_dollars=w * self.account_value,
                stop=stop, recent_return=self._recent_return(r.ticker, as_of)))

        new_buys = sum(1 for rec in recs
                       if rec.direction == Direction.BUY and rec.suggested_weight > 0
                       and rec.ticker not in current_holdings)
        held_buys = {rec.ticker for rec in recs if rec.direction == Direction.BUY}
        exits = sum(1 for t in current_holdings if t not in held_buys)
        dd = self.breaker.current_drawdown(equity_curve) if equity_curve else 0.0

        return DailyReport(
            as_of=as_of,
            summary=build_summary(new_buys, exits, breached, dd),
            risk_status="breached" if breached else "within limits",
            survivorship_biased=self.store.is_survivorship_biased(),
            recommendations=recs,
        )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_report_builder.py -v`
Expected: PASS (all three).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/report/builder.py tests/test_report_builder.py
git commit -m "feat: ReportBuilder orchestrator (ranking + risk + breaker -> DailyReport)"
```

---

## Task 4: Text renderer

**Files:**
- Create: `src/barstore/report/render.py`
- Test: `tests/test_render.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_render.py
from barstore.report.recommendation import Recommendation, DailyReport
from barstore.report.render import render_text


def _report():
    rec = Recommendation(ticker="AAA", direction="BUY", rank=1, score=80.0,
                         contributions={"ma_crossover": 80.0}, current_price=14.0,
                         suggested_weight=1.0, suggested_dollars=100000.0,
                         stop=12.88, recent_return=0.0)
    return DailyReport(as_of="2020-01-05",
                       summary="1 new buy, 0 exits; portfolio risk within limits.",
                       risk_status="within limits", survivorship_biased=True,
                       recommendations=[rec])


def test_render_contains_summary_and_row():
    out = render_text(_report())
    assert "2020-01-05" in out
    assert "1 new buy, 0 exits; portfolio risk within limits." in out
    assert "SURVIVORSHIP-BIASED" in out          # stamp shown
    assert "AAA" in out and "BUY" in out
    assert "12.88" in out                        # stop rendered


def test_render_handles_no_stop():
    rep = _report()
    rep.recommendations[0].stop = None
    rep.recommendations[0].direction = "HOLD"
    out = render_text(rep)
    assert "AAA" in out                          # row still rendered, no crash
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_render.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/report/render.py
def render_text(report) -> str:
    lines = [f"Daily Report — {report.as_of}"]
    if report.survivorship_biased:
        lines.append("⚠️ SURVIVORSHIP-BIASED — results optimistic")
    lines.append(report.summary)
    lines.append("")
    lines.append(f"{'RANK':<5}{'TICKER':<8}{'DIR':<6}{'SCORE':>8}{'PRICE':>10}"
                 f"{'WEIGHT':>8}{'$SIZE':>12}{'STOP':>10}")
    for r in report.recommendations:
        stop = f"{r.stop:.2f}" if r.stop is not None else "-"
        lines.append(f"{r.rank:<5}{r.ticker:<8}{r.direction:<6}{r.score:>8.2f}"
                     f"{r.current_price:>10.2f}{r.suggested_weight:>8.2f}"
                     f"{r.suggested_dollars:>12.2f}{stop:>10}")
    return "\n".join(lines)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_render.py -q`
Expected: PASS (both).

- [ ] **Step 5: Run the whole suite**

Run: `pytest -q`
Expected: all tests PASS (every layer).

- [ ] **Step 6: Commit**

```bash
git add src/barstore/report/render.py tests/test_render.py
git commit -m "feat: text renderer for the daily report"
```

---

## Spec coverage check

| Spec requirement | Task |
|---|---|
| REQ-9.1 ranked recs w/ direction, conviction, factors, price, size, stop, recent action | 1 (fields), 3 (computed) |
| REQ-9.2 templated summary line | 2, 3 |
| REQ-9.3 traceability (contributions per rec) | 1 (`contributions`), 3 |
| REQ-3.2 suggested size + stop per signal | 3 |
| REQ-6.2 drawdown breaker halts new buys | 3 (`breached` suppresses weights) |
| REQ-5.4 survivorship stamp | 3 (from store_meta), 4 (rendered) |
| structured-data-first + to_dict for web app | 1 (`to_dict`), 4 (text view) |

---

## Self-review notes

- **Type consistency:** `Recommendation(...)` and `DailyReport(...)` fields are identical across Tasks 1, 3, 4. `build_summary(new_buys, exits, breached, drawdown=0.0)` consistent (Tasks 2, 3). `ReportBuilder(store, ranker, risk_constructor, account_value, stop_pct, max_drawdown, recent_window).build(as_of, current_holdings, equity_curve)` matches its test. Consumes `Ranker.rank` (RankedScore: ticker/direction/rank/score/contributions), `RiskManagedConstructor.target_weights(signals)`, `stop_level`, `DrawdownBreaker` — all as previously defined.
- **No placeholders:** every step ships runnable code + command + expected result.
- **Hand-computed goldens:** AAA BUY rank 1, score 80, weight 1.0, $100,000, stop `14·0.92 = 12.88`; summary plural/singular; breach suppresses buys; holdings diff → 1 exit.

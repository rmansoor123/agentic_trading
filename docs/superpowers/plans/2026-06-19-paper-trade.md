# Paper-Trade Mode & Live Scorecard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close the loop — journal daily recommendations, evaluate their realized forward outcomes vs SPY, and produce a live scorecard that flags divergence from backtest expectation — all reusing the existing `ReportBuilder` (no parallel live code).

**Architecture:** `PaperJournal` persists recs to Parquet; `OutcomeEvaluator` computes realized forward returns once future bars exist; `LiveScorecard` aggregates and compares to the backtest `Scorecard`; `record_recommendations` is the thin "same code path" helper around `ReportBuilder.build`.

**Tech Stack:** Python 3.12+ · pandas/pyarrow · pytest. Reuses data/report/eval layers.

See spec: `docs/superpowers/specs/2026-06-19-paper-trade-design.md`.

---

## File Structure

```
src/barstore/paper/
  __init__.py
  journal.py           # PaperJournal
  outcome.py           # OutcomeEvaluator
  livescorecard.py     # LiveScorecard
  record.py            # record_recommendations()
tests/
  test_journal.py  test_outcome.py  test_livescorecard.py  test_record.py
```

---

## Task 1: PaperJournal + scaffold

**Files:**
- Create: `src/barstore/paper/__init__.py` (empty)
- Create: `src/barstore/paper/journal.py`
- Test: `tests/test_journal.py`

- [ ] **Step 1: Create the empty package file**

```bash
mkdir -p src/barstore/paper
touch src/barstore/paper/__init__.py
```

- [ ] **Step 2: Write the failing test**

```python
# tests/test_journal.py
from barstore.paper.journal import PaperJournal, JOURNAL_COLUMNS
from barstore.report.recommendation import Recommendation, DailyReport


def _report(as_of, recs):
    return DailyReport(as_of=as_of, summary="s", risk_status="within limits",
                       survivorship_biased=True, recommendations=recs)


def _rec(ticker, direction, weight):
    return Recommendation(ticker=ticker, direction=direction, rank=1, score=10.0,
                          contributions={}, current_price=100.0, suggested_weight=weight,
                          suggested_dollars=weight * 1000, stop=92.0 if direction == "BUY" else None,
                          recent_return=0.0)


def test_record_logs_actionable_recs_and_skips_hold(tmp_path):
    j = PaperJournal(str(tmp_path / "journal.parquet"))
    j.record(_report("2020-01-02", [_rec("AAA", "BUY", 0.5),
                                    _rec("BBB", "HOLD", 0.0),
                                    _rec("CCC", "SELL", 0.0)]))
    df = j.load()
    assert list(df.columns) == JOURNAL_COLUMNS
    assert set(df["ticker"]) == {"AAA", "CCC"}             # HOLD skipped
    assert df[df["ticker"] == "AAA"].iloc[0]["entry_ref_price"] == 100.0


def test_record_appends(tmp_path):
    j = PaperJournal(str(tmp_path / "journal.parquet"))
    j.record(_report("2020-01-02", [_rec("AAA", "BUY", 0.5)]))
    j.record(_report("2020-01-03", [_rec("AAA", "BUY", 0.5)]))
    assert len(j.load()) == 2


def test_load_empty_when_missing(tmp_path):
    j = PaperJournal(str(tmp_path / "nope.parquet"))
    assert j.load().empty
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/test_journal.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 4: Write minimal implementation**

```python
# src/barstore/paper/journal.py
import os

import pandas as pd

JOURNAL_COLUMNS = ["as_of", "ticker", "direction", "score",
                   "suggested_weight", "entry_ref_price", "stop"]


class PaperJournal:
    """Parquet-backed log of daily recommendations (REQ-8.2)."""

    def __init__(self, path: str):
        self.path = path

    def load(self) -> pd.DataFrame:
        if not os.path.exists(self.path):
            return pd.DataFrame(columns=JOURNAL_COLUMNS)
        return pd.read_parquet(self.path)

    def record(self, report) -> None:
        rows = [{
            "as_of": report.as_of, "ticker": r.ticker, "direction": r.direction,
            "score": r.score, "suggested_weight": r.suggested_weight,
            "entry_ref_price": r.current_price, "stop": r.stop,
        } for r in report.recommendations if r.direction != "HOLD"]
        new = pd.DataFrame(rows, columns=JOURNAL_COLUMNS)
        existing = self.load()
        combined = pd.concat([existing, new], ignore_index=True) if not existing.empty else new
        combined.to_parquet(self.path, index=False)
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/test_journal.py -q`
Expected: PASS (all three).

- [ ] **Step 6: Commit**

```bash
git add src/barstore/paper/__init__.py src/barstore/paper/journal.py tests/test_journal.py
git commit -m "feat: PaperJournal (parquet log of daily recommendations)"
```

---

## Task 2: OutcomeEvaluator

**Files:**
- Create: `src/barstore/paper/outcome.py`
- Test: `tests/test_outcome.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_outcome.py
import pandas as pd
from barstore.store.barstore import BarStore
from barstore.paper.outcome import OutcomeEvaluator
from barstore.paper.journal import JOURNAL_COLUMNS


def _store(tmp_path):
    store = BarStore(str(tmp_path))
    # AAA: enter 2020-01-03 open 100, exit 2020-01-06 close 110 -> +10%
    store.write_bars(pd.DataFrame([
        {"ticker": "AAA", "date": "2020-01-02", "open": 99, "high": 99, "low": 99, "close": 99, "volume": 1, "source": "e", "ingested_at": "t"},
        {"ticker": "AAA", "date": "2020-01-03", "open": 100, "high": 110, "low": 100, "close": 105, "volume": 1, "source": "e", "ingested_at": "t"},
        {"ticker": "AAA", "date": "2020-01-06", "open": 108, "high": 112, "low": 108, "close": 110, "volume": 1, "source": "e", "ingested_at": "t"},
    ]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    # SPY: enter 100, exit 105 -> +5%
    store.write_benchmark(pd.DataFrame([
        {"date": "2020-01-02", "open": 99, "high": 99, "low": 99, "close": 99, "volume": 1},
        {"date": "2020-01-03", "open": 100, "high": 106, "low": 100, "close": 102, "volume": 1},
        {"date": "2020-01-06", "open": 104, "high": 106, "low": 104, "close": 105, "volume": 1},
    ]))
    store.set_meta(universe_asof="2020-01-06", history_range="2020", vendor="e")
    store.mark_validated("t")
    return store


def _journal(rows):
    return pd.DataFrame(rows, columns=JOURNAL_COLUMNS)


def test_forward_return_abs_and_vs_benchmark(tmp_path):
    store = _store(tmp_path)
    j = _journal([{"as_of": "2020-01-02", "ticker": "AAA", "direction": "BUY",
                   "score": 10.0, "suggested_weight": 0.5, "entry_ref_price": 99.0, "stop": 92.0}])
    out = OutcomeEvaluator(store, horizon=2).evaluate(j)
    row = out.iloc[0]
    assert abs(row["forward_return"] - 0.10) < 1e-9       # 100 -> 110
    assert abs(row["benchmark_return"] - 0.05) < 1e-9     # 100 -> 105
    assert abs(row["excess_return"] - 0.05) < 1e-9
    assert bool(row["worked"]) is True                    # beat SPY


def test_insufficient_future_data_is_skipped(tmp_path):
    store = _store(tmp_path)
    # as_of on the last date -> no future bars
    j = _journal([{"as_of": "2020-01-06", "ticker": "AAA", "direction": "BUY",
                   "score": 10.0, "suggested_weight": 0.5, "entry_ref_price": 110.0, "stop": 101.0}])
    out = OutcomeEvaluator(store, horizon=2).evaluate(j)
    assert len(out) == 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_outcome.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/paper/outcome.py
import pandas as pd

_FAR = "9999-12-31"
OUTCOME_COLUMNS = ["as_of", "ticker", "direction", "forward_return",
                   "benchmark_return", "excess_return", "worked"]


class OutcomeEvaluator:
    """Realized forward return per logged recommendation, absolute and vs SPY (REQ-8.3)."""

    def __init__(self, store, horizon: int = 5):
        self.store = store
        self.horizon = horizon

    def _forward(self, bars: pd.DataFrame, as_of: str):
        fut = bars[bars["date"] > as_of].sort_values("date").reset_index(drop=True)
        if len(fut) < self.horizon:
            return None
        entry = float(fut.iloc[0]["open"])
        exit_ = float(fut.iloc[self.horizon - 1]["close"])
        return exit_ / entry - 1.0 if entry else None

    def evaluate(self, journal_df: pd.DataFrame) -> pd.DataFrame:
        results = []
        bench = self.store.benchmark("0000-01-01", _FAR, as_of=_FAR)
        for _, r in journal_df.iterrows():
            as_of = r["as_of"]
            bars = self.store.history(r["ticker"], "0000-01-01", _FAR, as_of=_FAR)
            fr = self._forward(bars, as_of)
            if fr is None:
                continue
            br = self._forward(bench, as_of)
            br = 0.0 if br is None else br
            excess = fr - br
            worked = excess > 0 if r["direction"] == "BUY" else excess < 0
            results.append({
                "as_of": as_of, "ticker": r["ticker"], "direction": r["direction"],
                "forward_return": fr, "benchmark_return": br,
                "excess_return": excess, "worked": worked,
            })
        return pd.DataFrame(results, columns=OUTCOME_COLUMNS)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_outcome.py -v`
Expected: PASS (both).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/paper/outcome.py tests/test_outcome.py
git commit -m "feat: OutcomeEvaluator (realized forward return vs SPY)"
```

---

## Task 3: LiveScorecard

**Files:**
- Create: `src/barstore/paper/livescorecard.py`
- Test: `tests/test_livescorecard.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_livescorecard.py
import types
import pandas as pd
from barstore.paper.livescorecard import LiveScorecard
from barstore.paper.outcome import OUTCOME_COLUMNS


def _outcomes(worked_flags, excess=0.01):
    rows = [{"as_of": "2020-01-02", "ticker": f"T{i}", "direction": "BUY",
             "forward_return": excess, "benchmark_return": 0.0,
             "excess_return": excess, "worked": w}
            for i, w in enumerate(worked_flags)]
    return pd.DataFrame(rows, columns=OUTCOME_COLUMNS)


def test_aggregates_win_rate_and_excess():
    sc = LiveScorecard.from_outcomes(_outcomes([True, True, False, True]))
    assert sc.num_evaluated == 4
    assert abs(sc.win_rate - 0.75) < 1e-9
    assert abs(sc.avg_excess_return - 0.01) < 1e-9


def test_divergence_flagged_when_far_below_backtest():
    backtest = types.SimpleNamespace(win_rate=0.60)
    sc = LiveScorecard.from_outcomes(_outcomes([True, False, False, False, False]),
                                     backtest_scorecard=backtest, divergence_threshold=0.25)
    assert sc.win_rate == 0.20
    assert sc.divergence is True
    assert "DIVERGENCE" in sc.note


def test_no_divergence_when_aligned():
    backtest = types.SimpleNamespace(win_rate=0.60)
    sc = LiveScorecard.from_outcomes(_outcomes([True, True, True, False, False]),
                                     backtest_scorecard=backtest, divergence_threshold=0.25)
    assert sc.divergence is False


def test_empty_outcomes_pending():
    sc = LiveScorecard.from_outcomes(_outcomes([]))
    assert sc.num_evaluated == 0
    assert sc.divergence is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_livescorecard.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/paper/livescorecard.py
from dataclasses import dataclass


@dataclass
class LiveScorecard:
    num_evaluated: int
    win_rate: float
    avg_excess_return: float
    avg_forward_return: float
    expected_win_rate: float
    divergence: bool
    note: str

    @classmethod
    def from_outcomes(cls, outcomes, backtest_scorecard=None,
                      divergence_threshold: float = 0.25) -> "LiveScorecard":
        expected = float(backtest_scorecard.win_rate) if backtest_scorecard is not None else 0.0
        n = len(outcomes)
        if n == 0:
            return cls(0, 0.0, 0.0, 0.0, expected, False, "no evaluated outcomes yet")
        win_rate = float(outcomes["worked"].mean())
        avg_excess = float(outcomes["excess_return"].mean())
        avg_fwd = float(outcomes["forward_return"].mean())
        divergence = backtest_scorecard is not None and (expected - win_rate) > divergence_threshold
        note = (f"DIVERGENCE: realized win-rate {win_rate:.0%} far below backtest "
                f"{expected:.0%} — likely overfit or wrong cost model"
                if divergence else "in line with backtest expectation")
        return cls(n, win_rate, avg_excess, avg_fwd, expected, divergence, note)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_livescorecard.py -q`
Expected: PASS (all four).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/paper/livescorecard.py tests/test_livescorecard.py
git commit -m "feat: LiveScorecard with backtest-divergence detection"
```

---

## Task 4: record_recommendations (same-code-path helper)

**Files:**
- Create: `src/barstore/paper/record.py`
- Test: `tests/test_record.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_record.py
import pandas as pd
from barstore.store.barstore import BarStore
from barstore.strategy.runner import StrategyRunner
from barstore.strategy.baselines.ma_crossover import MACrossover
from barstore.ranking.combiner import WeightedEnsemble
from barstore.ranking.ranker import Ranker
from barstore.risk.sizing import FixedFractional
from barstore.risk.constructor import RiskManagedConstructor
from barstore.report.builder import ReportBuilder
from barstore.paper.journal import PaperJournal
from barstore.paper.record import record_recommendations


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


def test_record_recommendations_uses_report_builder_and_journals(tmp_path):
    store = _store(tmp_path)
    runner = StrategyRunner(store, lookback=10)
    ranker = Ranker(runner, [MACrossover(fast=2, slow=4, k=10.0)], WeightedEnsemble(),
                    {"ma_crossover": 1.0})
    risk = RiskManagedConstructor(store, FixedFractional(), max_position=1.0, max_total=1.0)
    rb = ReportBuilder(store, ranker, risk, account_value=100000.0, stop_pct=0.08)
    journal = PaperJournal(str(tmp_path / "journal.parquet"))

    report = record_recommendations(rb, journal, as_of="2020-01-05", current_holdings=[])

    assert report.recommendations[0].ticker == "AAA"      # report is the real DailyReport
    df = journal.load()
    assert set(df["ticker"]) == {"AAA"}                    # journaled the BUY
    assert df.iloc[0]["direction"] == "BUY"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_record.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/paper/record.py
def record_recommendations(report_builder, journal, as_of, current_holdings=None,
                           equity_curve=None):
    """Generate the daily report with the SAME ReportBuilder used in backtest, and log
    it to the paper journal (REQ-8.1 anti-drift + REQ-8.2 log-before-capital)."""
    report = report_builder.build(as_of, current_holdings=current_holdings,
                                  equity_curve=equity_curve)
    journal.record(report)
    return report
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_record.py -v`
Expected: PASS.

- [ ] **Step 5: Run the whole suite**

Run: `pytest -q`
Expected: all tests PASS (every layer).

- [ ] **Step 6: Commit**

```bash
git add src/barstore/paper/record.py tests/test_record.py
git commit -m "feat: record_recommendations (same-code-path live generation + journaling)"
```

---

## Spec coverage check

| Spec requirement | Task |
|---|---|
| REQ-8.1 same model code live (no parallel path) | 4 (`record_recommendations` reuses `ReportBuilder.build`) |
| REQ-8.2 paper-trade: log every recommendation | 1 (PaperJournal), 4 |
| REQ-8.3 live scorecard: did signals work, vs backtest, flag divergence | 2 (OutcomeEvaluator), 3 (LiveScorecard) |
| outcome tracked vs SPY (benchmark honesty) | 2 (`excess_return`, `worked`) |

---

## Self-review notes

- **Type consistency:** `JOURNAL_COLUMNS` / `PaperJournal.record(report)` / `load()` consistent (Tasks 1, 2, 4). `OUTCOME_COLUMNS` / `OutcomeEvaluator(store, horizon).evaluate(journal_df)` consistent (Tasks 2, 3). `LiveScorecard.from_outcomes(outcomes, backtest_scorecard, divergence_threshold)` matches its test. `record_recommendations(report_builder, journal, as_of, current_holdings, equity_curve)` calls `ReportBuilder.build` with the exact signature from sub-project 7.
- **No placeholders:** every step ships runnable code + command + expected result.
- **Hand-computed goldens:** forward return `100→110 = 0.10`, SPY `100→105 = 0.05`, excess `0.05`, worked True; win_rate `0.75`; divergence trips at expected 0.60 vs realized 0.20.
- **Note:** `OutcomeEvaluator` reads future bars via `as_of=_FAR` (full series) — this is *post-hoc* outcome measurement of already-issued recs, not a look-ahead in decision-making (decisions were made earlier at their own `as_of`).

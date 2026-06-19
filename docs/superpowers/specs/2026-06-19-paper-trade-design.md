# Paper-Trade Mode & Live Scorecard — Design Spec

**Date:** 2026-06-19
**Status:** Approved (design); pending implementation plan
**Sub-project:** 8 of N — the final core piece; closes the loop from recommendation to realized outcome
**Source requirements:** Section 8 (REQ-8.1, 8.2, 8.3).
**Depends on:** sub-projects 1 (`BarStore`), 7 (`ReportBuilder`/`DailyReport`), 6 (`Scorecard` for the backtest expectation).

---

## 1. Scope & the REQ-8.1 guarantee

REQ-8.1 requires **the same model code live as in backtest — only the data source differs**. This holds structurally already: `ReportBuilder.build(as_of=...)` reads everything through `BarStore` by `as_of`. The backtester loops `as_of` over history; **live is the identical call with `as_of = today`** (the store holding today's EOD data, plus a live snapshot via the adapter). So this sub-project adds **no parallel model code** — only journaling, outcome tracking, and a live scorecard around that same call.

**In scope:** `PaperJournal` (persist daily recommendations + later outcomes), `OutcomeEvaluator` (realized forward returns), `LiveScorecard` (aggregate + backtest-divergence detection), and a thin `record_recommendations` helper that calls the *same* `ReportBuilder`.

**Out of scope:** cron/scheduling and live-feed credentials (ops/deployment); real-capital execution (revisit only after a long paper track record, per the requirements).

---

## 2. Components

- **`PaperJournal(path)`** — Parquet-backed (consistent with `BarStore`). `record(report)` appends the report's actionable recs (direction ≠ HOLD) as rows `as_of, ticker, direction, score, suggested_weight, entry_ref_price, stop`; `load()` returns the full journal. REQ-8.2: log every recommendation *before* real capital follows.
- **`OutcomeEvaluator(store, horizon=5)`** — for each journal row, once `horizon` future bars exist: enter at `as_of+1` open, value at the `horizon`-th future close; compute **absolute forward return** and **benchmark (SPY) forward return** over the same window; `excess_return = forward − benchmark`; `worked = excess_return > 0` for BUY (sign-flipped for SELL). Rows without enough future data are skipped (outcome still pending).
- **`LiveScorecard.from_outcomes(outcomes, backtest_scorecard=None, divergence_threshold=0.25)`** — aggregates `num_evaluated`, `win_rate` (fraction worked), `avg_excess_return`, `avg_forward_return`; compares `win_rate` to the backtest `Scorecard.win_rate`; sets `divergence=True` and a loud note when realized falls short by more than the threshold — "likely overfit or wrong cost model" (REQ-8.3).
- **`record_recommendations(report_builder, journal, as_of, current_holdings=None, equity_curve=None)`** — calls `report_builder.build(...)` (unchanged) and journals the result. The one-line embodiment of "no code path differs from backtest."

---

## 3. Data flow

```
LIVE:   ReportBuilder.build(as_of=today)   ─ same call as backtest ─▶ DailyReport
              └─▶ PaperJournal.record(report)                 # REQ-8.2
LATER:  OutcomeEvaluator(store, horizon).evaluate(journal)    # realized fwd returns (abs + vs SPY)
              └─▶ LiveScorecard.from_outcomes(outcomes, backtest_scorecard)  # REQ-8.3 + DIVERGENCE
```

---

## 4. Decisions (confirmed)

1. **Live reuses `ReportBuilder`** — no parallel implementation (REQ-8.1 anti-drift).
2. **Outcome = horizon forward return, tracking both absolute and vs-SPY**; "worked" = beats SPY over the window (benchmark-honesty); horizon configurable.
3. **Parquet journal** (consistent with the data layer).

---

## 5. Testing

Golden, seeded `BarStore`, offline:
- `PaperJournal.record` from a `DailyReport` → `load()` returns the actionable rows; a second record appends; HOLDs excluded.
- `OutcomeEvaluator`: AAA enters next open 100, exits horizon close 110 → forward 0.10; SPY 100→105 → 0.05; excess 0.05; `worked True`. A row with insufficient future data is skipped.
- `LiveScorecard`: outcomes with a known worked-fraction → correct `win_rate`/`avg_excess_return`; divergence flag trips when realized win-rate is far below the backtest scorecard and stays quiet when aligned; empty outcomes → no divergence, pending note.
- `record_recommendations`: end-to-end with a real `ReportBuilder` writes journal rows for the BUYs, using `build` unchanged.

---

## 6. File structure (proposed)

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

## 7. Out of scope / deferred

- Scheduling/cron + live-feed credentials → ops/deployment.
- Real-capital order execution → only after a long paper record (per requirements).
- Web rendering of the live scorecard → web-app sub-project (consumes the same data).

# Daily Recommendation Report — Design Spec

**Date:** 2026-06-19
**Status:** Approved (design); pending implementation plan
**Sub-project:** 7 of N — the output that talks to the human
**Source requirements:** Section 9 (REQ-9.1, 9.2, 9.3); also surfaces REQ-3.2 (stop/size per signal), REQ-5.4 (survivorship stamp), REQ-6.2 (drawdown halt).
**Depends on:** sub-projects 1 (`BarStore`), 4 (`Ranker`), 5 (`RiskManagedConstructor`, `stop_level`, `DrawdownBreaker`).

---

## 1. Scope

A daily, deterministic recommendation report for an `as_of` date.

**In scope:**
- A `DailyReport` (structured data) with ranked `Recommendation`s, a templated summary line, and risk status.
- A `ReportBuilder.build(...)` **orchestrator** that runs Ranker → risk sizing/stops → drawdown check internally.
- A `render_text(report)` terminal renderer and `report.to_dict()` for the planned web app.

**Out of scope:** the web UI (its own sub-project); persisting recommendations/outcomes over time (paper-trade tracking, #8); free-text/LLM narrative (explicitly deferred per the requirements — the summary is templated).

---

## 2. Design choices

1. **Structured data first.** `build(...)` returns a `DailyReport` dataclass; `render_text` and `to_dict` are thin views over it — no rendering lock-in (same pattern as the scorecard series).
2. **Orchestrator entry point.** One call assembles the day; the pure assembly (ranked + sizes + stops → `DailyReport`) stays separately testable.
3. **Breaker gates output.** When the drawdown breaker trips, new BUYs are suppressed and the summary says so — enforcing REQ-6.2 at the point of recommendation.

---

## 3. Components & data flow

```
ReportBuilder.build(as_of, current_holdings, equity_curve)
   │  Ranker.rank(as_of)                              → ranked signals (+ contributions)
   │  DrawdownBreaker.should_halt(equity_curve)       → breached?
   │  BUYs → Signals → RiskManagedConstructor.target_weights → weights (empty if breached)
   │  per name: current_price, stop_level, suggested $ = weight × account_value, recent_return
   │  diff vs current_holdings                        → new buys / exits
   ▼
 DailyReport { as_of, summary, risk_status, survivorship_biased, recommendations[] }
```

- **`Recommendation`** (dataclass): `ticker, direction, rank, score, contributions (dict, traceability), current_price, suggested_weight, suggested_dollars, stop (float|None), recent_return`. Every field computed (REQ-9.1, REQ-9.3).
- **`DailyReport`** (dataclass): `as_of, summary, risk_status, survivorship_biased, recommendations`; `to_dict()` for JSON/web.
- **`build_summary(new_buys, exits, breached, drawdown)`** (REQ-9.2): templated. Normal → `"3 new buys, 1 exit; portfolio risk within limits."`; breached → `"⚠️ RISK LIMIT BREACHED (drawdown -22%) — no new buys."`. Rules over computed values, never free text.
- **`ReportBuilder`**: holds `store, ranker, risk_constructor, account_value, stop_pct, max_drawdown`. `build(as_of, current_holdings=None, equity_curve=None)`.
- **Survivorship stamp**: `survivorship_biased` copied from `BarStore.store_meta()` and shown by the renderer (REQ-5.4).

Helpers: `current_price` and `recent_return` come from `BarStore.history(ticker, ..., as_of)` (point-in-time). `recent_return` = trailing 5-day return (0 if insufficient history). BUYs sized > 0 get a stop; non-BUY / unsized names get `stop=None`.

---

## 4. Summary & diff rules

- **new buys** = recommended BUY with `suggested_weight > 0` and ticker not in `current_holdings`.
- **exits** = a held ticker that is no longer a BUY today.
- **breached** → weights empty, `new buys = 0`, summary states the breach + drawdown, `risk_status = "breached"`.

---

## 5. Testing

Golden, seeded `BarStore`, offline:
- Uptrend AAA → report with AAA BUY, correct rank/score/contributions, `suggested_dollars = weight × account_value`, `stop = price × (1 − stop_pct)`, recent_return computed.
- Summary text: `(3, 1, False)` → `"3 new buys, 1 exit; portfolio risk within limits."`; singular/plural handled.
- Breaker tripped (equity `[100, 70]`, max_dd `0.2`) → summary states breach, no new buys, `risk_status == "breached"`, weights empty.
- `current_holdings` diff → correct new-buy/exit counts.
- `survivorship_biased` stamp present and rendered.
- `to_dict()` round-trips structure; `render_text` contains the summary and one row per recommendation.

---

## 6. File structure (proposed)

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

## 7. Out of scope / deferred

- Web UI rendering of the report → web-app sub-project (consumes `to_dict()`).
- Persisting daily recommendations + realized outcomes → paper-trade mode (#8).
- LLM/narrative explanation layer → explicitly deferred by the requirements.

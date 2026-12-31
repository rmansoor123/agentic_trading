# Trading system, step 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (native; the user said "get going"). Steps use checkbox syntax.

**Goal:** one page that shows what is trending over 1 to 12 months, which strategies and signals the system uses for each kind of trader, and today's leads with every check behind each one.

**Architecture:** pure math in `barstore/trend.py`; words in `barstore/system/rulebook.py`; leads in `barstore/system/leads.py`; `scripts/precompute_system.py` writes `data/system.json` nightly after the plan; `/api/system` serves it; `System.tsx` shows it.

**Spec:** `docs/superpowers/specs/2026-12-30-trading-system-design.md` and the user's notes of 2026-12-30.

## Global Constraints
- Buys and shorts both; practice only, no orders. Existing pages unchanged; one menu entry added.
- A lead shows value, requirement and pass/fail for each check, plus what speaks against it and its strategy's record. Unproven is said plainly.
- No API calls. A failure never fails the pipeline. Costs and position sizing stay out.

## Review Focus
- Stock with under 12 months of prices: long windows are "too new", never "no trend" or a crash.
- Missing or shrinking company figures: check fails with "not known", never passes.
- Prices older than the last session: the stock is left out.
- A lead reporting earnings before its exit: shown as a warning.
- Daily Book not built for the same day: its leads are left out with a note.

## Tasks
- [ ] 1. `trend.py`: `WINDOWS`; `measure(close, spy) -> dict[str, dict[str, DataFrame]]` (grade -3..3 and each check); `age(grades) -> str`. Tests: rising, falling, flat, short history, mirror symmetry.
- [ ] 2. `system/growth.py`: `growth(quarters, as_of) -> DataFrame` one row a ticker, state growing/shrinking/mixed/None and its figures. Tests: filing date respected, stale figures dropped.
- [ ] 3. `system/rulebook.py`: `PERSONAS`, `SIGNALS`, `STRATEGIES` (the 40). Tests: 40 unique, valid personas and statuses, no "on trial" without a rule.
- [ ] 4. `system/leads.py`: leader-dip leads (triggered, waiting) and Daily Book leads (from new `book/parts.parquet`). Tests: each check, trigger price, earnings warning, stale book.
- [ ] 5. script, pipeline line, `/api/system`, log of picks `system_log.parquet`, page, menu. Tests: endpoint empty and full; then the whole suite, a preview, deploy.

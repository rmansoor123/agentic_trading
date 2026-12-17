# Conviction Playbook Implementation Plan

> **For agentic workers:** executed inline (subagent review at the end). Steps use checkbox syntax.

**Goal:** Every daily lead — tested lab shorts (all + large caps) and the legacy buy setups — gets a
deterministic conviction score (0-100, tier High/Medium/Low); the Horizons page shows longs and
shorts again, sorted by conviction; the ledger journals the score and reports results by tier.

**Architecture:** `barstore.conviction` (pure scoring), `scripts/precompute_conviction.py` (pipeline
step after lab leads, before the ledger: scores each lead file in place and writes
`data/playbook.parquet`), ledger columns `conviction`/`conviction_parts` + `by_conviction` summary,
`PlaybookService` + `/api/playbook`, `/api/playbook/track`, Horizons page on the playbook.

**Spec:** user decisions in conversation 2026-12-16: conviction on every lead; show all, sorted by
conviction; tiers High >= 70, Medium 50-69, Low < 50; monitor following-day results by tier.

## Global Constraints
- Deterministic: same inputs -> same score; no LLM in the decision path.
- Point in time: the live-record component uses only outcomes of leads with as_of < the scoring date.
- Never regress: the lab endpoints and lead files keep their columns; new columns are additive.
- Score parts (raw points): evidence 0-30, strength 0-25, agreement 0-20, conflicts -15-0, fit 0-10;
  conviction = round(100 * clip(sum, 0, 85) / 85).

### Task 1: barstore.conviction — record table, context, score
### Task 2: scripts/precompute_conviction.py + pipeline.sh step
### Task 3: ledger conviction columns + by_conviction summary + update_ledger report
### Task 4: PlaybookService + routes
### Task 5: Horizons page (playbook, conviction badges, track-record panel)
### Task 6: full suite, review, merge, real run

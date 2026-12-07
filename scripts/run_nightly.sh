#!/bin/bash
# Nightly incremental update + leads re-precompute (launchd-scheduled, weekday 6 AM).
# Brings the store current with the prior trading day's EOD, then rebuilds the leads
# cache so the screener is fresh before market open. Does NOT refresh fundamentals
# (the 10x-cost endpoint) — those are refreshed separately/periodically.
cd /Users/ranakhan/ClaudeCodeTest/Agentic_Trading || exit 1
set -a; source .env; set +a
export BARSTORE_DATA_DIR="$(pwd)/data"
LOG="$(pwd)/scripts/nightly.log"
echo "=== $(date) nightly start ===" >> "$LOG"
.venv/bin/python scripts/update_daily.py         >> "$LOG" 2>&1
# signal-lab event data: earnings calendar, insider filings, news sentiment (lab Phase 2)
.venv/bin/python scripts/update_events.py        >> "$LOG" 2>&1
.venv/bin/python scripts/refresh_report.py       >> "$LOG" 2>&1
.venv/bin/python scripts/precompute_indicators.py >> "$LOG" 2>&1
# /market page: ETF returns + SPY attribution by sector and stock
.venv/bin/python scripts/precompute_market_map.py >> "$LOG" 2>&1
# idea book: score the user's own ideas at their 1/2/3/5/10-day checkpoints
.venv/bin/python scripts/update_ideas.py          >> "$LOG" 2>&1
# horizon-declared metrics for buckets 2-7 (setup detection + composite input)
.venv/bin/python scripts/precompute_metrics.py    >> "$LOG" 2>&1
# horizon-bucket leads: setup detection -> trade construction -> sizing -> gating
.venv/bin/python scripts/precompute_leads.py      >> "$LOG" 2>&1
# lab leads: long/short per bucket from the signals the signal lab validated (lab Phase 3)
.venv/bin/python scripts/precompute_lab_leads.py  >> "$LOG" 2>&1
# evidence ledger: journal today's leads, stamp outcomes on older ones
.venv/bin/python scripts/update_ledger.py         >> "$LOG" 2>&1
.venv/bin/python scripts/precompute_scored_leads.py >> "$LOG" 2>&1
# coverage guardrail: alert (non-fatal) if the store falls behind the authoritative
# symbol list, so a gap like the RBLX/SNOW miss can never sit silent again.
# threshold 300 reflects ~227 closed-end funds/preferreds in the CEF/preferred tail
.venv/bin/python scripts/audit_coverage.py --max-missing 300 >> "$LOG" 2>&1 \
  || echo "WARNING: coverage audit failed — run scripts/ingest_missing.py" >> "$LOG"
# one-time: extend the event-history backfill from the >$10B names to every company, then
# re-run the lab on the full set. Armed by data/expand_event_backfill.flag (2026-12-06); the
# flag stays until the backfill reports complete, so a short quota day resumes next night.
if [ -f data/expand_event_backfill.flag ]; then
  .venv/bin/python scripts/backfill_events.py --reserve 5000 >> "$LOG" 2>&1 \
    && rm -f data/expand_event_backfill.flag \
    && .venv/bin/python scripts/run_signal_lab.py --years 13 >> "$LOG" 2>&1 \
    && .venv/bin/python scripts/run_signal_lab.py --years 13 --universe large >> "$LOG" 2>&1
fi
echo "=== $(date) nightly done ===" >> "$LOG"

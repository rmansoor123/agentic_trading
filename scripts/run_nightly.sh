#!/bin/bash
# Morning safety net (launchd-scheduled, weekday 6 AM). The leads are normally built the
# evening before by run_eod.sh; this re-downloads the last day (the vendor's final bars)
# and runs the pipeline only if the evening run did not complete. Does NOT refresh fundamentals
# (the 10x-cost endpoint) — those are refreshed separately/periodically.
cd /Users/ranakhan/ClaudeCodeTest/Agentic_Trading || exit 1
set -a; source .env; set +a
export BARSTORE_DATA_DIR="$(pwd)/data"
LOG="$(pwd)/scripts/nightly.log"
echo "=== $(date) nightly start ===" >> "$LOG"
# the evening run (run_eod.sh) took the day's bars soon after the close; re-download the
# last stored day so the store keeps the vendor's final bars, and fetch any day it missed
.venv/bin/python scripts/update_daily.py --refetch-last >> "$LOG" 2>&1
if .venv/bin/python scripts/eod.py done >> "$LOG" 2>&1; then
  echo "evening run already built leads for the latest session — skipping the pipeline" >> "$LOG"
else
  # signal-lab event data: earnings calendar, insider filings, news sentiment (lab Phase 2)
  .venv/bin/python scripts/update_events.py        >> "$LOG" 2>&1
  source scripts/pipeline.sh
fi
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

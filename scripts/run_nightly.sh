#!/bin/bash
# Morning safety net (launchd-scheduled, weekday 6 AM). The leads are normally built the
# evening before by run_eod.sh; this re-downloads the last day (the vendor's final bars)
# and runs the pipeline only if the evening run did not complete. Does NOT refresh fundamentals
# (the 10x-cost endpoint) — those are refreshed separately/periodically.
cd /Users/ranakhan/ClaudeCodeTest/Agentic_Trading || exit 1
# keep the Mac awake until this script exits (on battery with the lid shut it still sleeps)
caffeinate -is -w $$ &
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
# intraday research store (data/intraday_hist): yesterday's 1-minute bars for the live
# watchlist, final by now. Research data only — a failure never fails the morning run.
.venv/bin/python scripts/ingest_intraday_hist.py topup >> "$LOG" 2>&1 \
  || echo "WARNING: intraday history top-up failed (research data; next run retries)" >> "$LOG"
# flow data (data/flow): FINRA's daily short-sale volume (published ~6 PM ET, after the
# evening run) and new short-interest settlement dates, then the pressure metrics.
# Research data — a failure never fails the morning run.
.venv/bin/python scripts/ingest_finra.py update >> "$LOG" 2>&1 \
  || echo "WARNING: FINRA flow update failed (research data; next run retries)" >> "$LOG"
# FINRA weekly off-exchange volume (dark pools, wholesalers): new weeks + last six refetched
.venv/bin/python scripts/ingest_offexchange.py >> "$LOG" 2>&1 \
  || echo "WARNING: FINRA off-exchange update failed (research data; next run retries)" >> "$LOG"
.venv/bin/python scripts/precompute_flow.py >> "$LOG" 2>&1 \
  || echo "WARNING: flow pressure metrics failed (research data; next run retries)" >> "$LOG"
# copy what cannot be downloaded again (trade log, lead history, options) out of data/
.venv/bin/python scripts/backup_data.py >> "$LOG" 2>&1 || echo "WARNING: backup failed" >> "$LOG"
echo "=== $(date) nightly done ===" >> "$LOG"
# for the app's Jobs page (src/barstore/job_status.py)
mkdir -p data/jobs && echo "{\"finished_at\": \"$(date -u +%Y-%m-%dT%H:%M:%S+00:00)\"}" > data/jobs/nightly.json

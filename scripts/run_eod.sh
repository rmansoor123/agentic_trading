#!/bin/bash
# End-of-day refresh (launchd, weekdays 1:15 PM Pacific). Waits for EODHD's bars for
# today (polls every 10 min until complete, gives up at 7 PM Pacific), then runs the
# whole pipeline so tomorrow's leads are ready the evening before. News sentiment runs
# last: no live signal uses it and its endpoint can be slow. The 6 AM run
# (run_nightly.sh) re-downloads the day and skips the pipeline when this completed.
cd /Users/ranakhan/ClaudeCodeTest/Agentic_Trading || exit 1
# keep the Mac awake until this script exits (on battery with the lid shut it still sleeps)
caffeinate -is -w $$ &
set -a; source .env; set +a
export BARSTORE_DATA_DIR="$(pwd)/data"
LOG="$(pwd)/scripts/eod.log"
echo "=== $(date) eod start ===" >> "$LOG"
if ! .venv/bin/python scripts/eod.py wait >> "$LOG" 2>&1; then
  echo "=== $(date) eod: no complete data today — the 6 AM run will do it ===" >> "$LOG"
  exit 0
fi
DAY="$(.venv/bin/python scripts/eod.py day)"
.venv/bin/python scripts/update_daily.py "$DAY"   >> "$LOG" 2>&1
# signal-lab event data: earnings calendar and insider filings before the leads
.venv/bin/python scripts/update_events.py "$DAY" --no-sentiment >> "$LOG" 2>&1
source scripts/pipeline.sh
if [ -z "$PIPELINE_FAILED" ]; then
  .venv/bin/python scripts/eod.py mark "$DAY"     >> "$LOG" 2>&1
  echo "=== $(date) eod leads done ===" >> "$LOG"
else
  echo "=== $(date) eod: a pipeline step failed — not marking done; the 6 AM run rebuilds ===" >> "$LOG"
fi
.venv/bin/python scripts/update_events.py "$DAY" --sentiment-only >> "$LOG" 2>&1
# copy what cannot be downloaded again (trade log, lead history, options) out of data/
.venv/bin/python scripts/backup_data.py >> "$LOG" 2>&1 || echo "WARNING: backup failed" >> "$LOG"
echo "=== $(date) eod done ===" >> "$LOG"

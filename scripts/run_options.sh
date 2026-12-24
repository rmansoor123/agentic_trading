#!/bin/bash
# Option-chain snapshot from Schwab, read-only market data (launchd com.agentictrading.options,
# weekdays 9:30 AM, 12:30 PM and 2:30 PM PT). The script decides: 9:30 only acts on days that
# close at 10 AM PT, 12:30 is the regular run, 2:30 catches a day the first two missed.
cd /Users/ranakhan/ClaudeCodeTest/Agentic_Trading || exit 1
# keep the Mac awake until this script exits (on battery with the lid shut it still sleeps)
caffeinate -is -w $$ &
set -a; source .env; set +a
export BARSTORE_DATA_DIR="$(pwd)/data"
echo "=== $(date) options snapshot ==="
.venv/bin/python -u scripts/snapshot_options.py

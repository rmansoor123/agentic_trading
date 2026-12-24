#!/bin/bash
# Daytime delayed-quote poller (launchd com.agentictrading.livepoll, weekdays 6:25 AM PT)
# and the nightly purge of temporary live data (com.agentictrading.livepurge, 5:05 PM PT).
#   run_live_poll.sh run | purge
cd /Users/ranakhan/ClaudeCodeTest/Agentic_Trading || exit 1
# keep the Mac awake until this script exits; the poller spans the session, so this also covers
# the live stream
caffeinate -is -w $$ &
set -a; source .env; set +a
export BARSTORE_DATA_DIR="$(pwd)/data"
LOG="$(pwd)/scripts/live_poll.log"
echo "=== $(date) live_poll ${1:-run} ===" >> "$LOG"
.venv/bin/python scripts/live_poll.py "${1:-run}" >> "$LOG" 2>&1

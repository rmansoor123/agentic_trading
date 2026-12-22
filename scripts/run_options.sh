#!/bin/bash
# Option-chain snapshot from Schwab, read-only market data (launchd com.agentictrading.options,
# weekdays 12:30 PM PT — late in the session so the day's option volume is nearly complete).
cd /Users/ranakhan/ClaudeCodeTest/Agentic_Trading || exit 1
set -a; source .env; set +a
export BARSTORE_DATA_DIR="$(pwd)/data"
echo "=== $(date) options snapshot ==="
.venv/bin/python scripts/snapshot_options.py

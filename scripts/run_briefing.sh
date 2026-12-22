#!/bin/bash
# Pre-market briefing (launchd com.agentictrading.briefing, weekdays 5:45 and 6:15 AM PT).
cd /Users/ranakhan/ClaudeCodeTest/Agentic_Trading || exit 1
set -a; source .env; set +a
export BARSTORE_DATA_DIR="$(pwd)/data"
echo "=== $(date) briefing ==="
.venv/bin/python scripts/precompute_briefing.py

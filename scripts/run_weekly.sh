#!/bin/bash
# Weekly fundamentals refresh (launchd-scheduled, Sunday 5 AM). Backfills/refreshes
# the valuation fields (pe, peg, roe, ...) for tickers still missing them, capped per
# run to stay under the EODHD quota. After this, the next nightly indicators
# precompute picks up the fresh fundamentals automatically.
cd /Users/ranakhan/ClaudeCodeTest/Agentic_Trading || exit 1
set -a; source .env; set +a
export BARSTORE_DATA_DIR="$(pwd)/data"
LOG="$(pwd)/scripts/weekly.log"
echo "=== $(date) weekly start ===" >> "$LOG"
.venv/bin/python scripts/refresh_fundamentals_weekly.py    >> "$LOG" 2>&1
# SPY holdings snapshot for the /market attribution (one API call)
.venv/bin/python scripts/refresh_spy_holdings.py           >> "$LOG" 2>&1
.venv/bin/python scripts/precompute_indicators.py          >> "$LOG" 2>&1
echo "=== $(date) weekly done ===" >> "$LOG"

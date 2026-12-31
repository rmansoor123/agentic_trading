#!/bin/bash
# Weekly fundamentals refresh (launchd-scheduled, Sunday 5 AM). Backfills/refreshes
# the valuation fields (pe, peg, roe, ...) for tickers still missing them, capped per
# run to stay under the EODHD quota. After this, the next nightly indicators
# precompute picks up the fresh fundamentals automatically.
cd /Users/ranakhan/ClaudeCodeTest/Agentic_Trading || exit 1
# keep the Mac awake until this script exits (on battery with the lid shut it still sleeps)
caffeinate -is -w $$ &
set -a; source .env; set +a
export BARSTORE_DATA_DIR="$(pwd)/data"
LOG="$(pwd)/scripts/weekly.log"
echo "=== $(date) weekly start ===" >> "$LOG"
# new listings: the daily update only extends tickers already stored, so an IPO (ANT,
# 2026-12) never entered the store until this ran by hand. ~3 calls per new ticker.
.venv/bin/python scripts/ingest_missing.py                 >> "$LOG" 2>&1
WEEKLY_FUNDAMENTALS_CAP=1000 .venv/bin/python scripts/refresh_fundamentals_weekly.py >> "$LOG" 2>&1
# company facts and quarterly statements for the screens: every covered stock (~28,000 calls), then the other listed companies
.venv/bin/python scripts/fetch_fundamentals.py --reserve 30000 --everyone >> "$LOG" 2>&1
.venv/bin/python scripts/refresh_company_values.py         >> "$LOG" 2>&1
.venv/bin/python scripts/precompute_screens.py             >> "$LOG" 2>&1
# SPY holdings snapshot for the /market attribution (one API call)
.venv/bin/python scripts/refresh_spy_holdings.py           >> "$LOG" 2>&1
.venv/bin/python scripts/precompute_indicators.py          >> "$LOG" 2>&1
# signal lab event tables: refetch the earnings calendar (~17 calls; keeps the EPS split
# basis current) and backfill uncovered tickers such as new listings, within budget
.venv/bin/python scripts/backfill_events.py --reserve 30000 >> "$LOG" 2>&1
# Market View: full breadth/industry rebuild, then the macro & industry lab
# (docs/superpowers/specs/2026-12-19-market-view-design.md). Before the signal lab, whose
# rs_vs_industry_63 reads the industry indexes.
.venv/bin/python scripts/update_macro.py market --full    >> "$LOG" 2>&1
.venv/bin/python scripts/run_macro_lab.py                  >> "$LOG" 2>&1
# signal lab: score every signal for every bucket and side (docs/superpowers/specs/2026-12-06-signal-lab-design.md)
.venv/bin/python scripts/run_signal_lab.py --years 13       >> "$LOG" 2>&1
# the same signals tested on stocks worth $2B+ that day -> data/lab_large/
.venv/bin/python scripts/run_signal_lab.py --years 13 --universe large >> "$LOG" 2>&1
# the historical opportunity database, on cleaned prices with the companies that no longer trade (about 6 minutes, no calls)
.venv/bin/python scripts/build_testset.py                  >> "$LOG" 2>&1 \
  && .venv/bin/python scripts/build_opportunities.py       >> "$LOG" 2>&1 \
  || echo "WARNING: opportunity database not rebuilt (the previous one stays)" >> "$LOG"
echo "=== $(date) weekly done ===" >> "$LOG"
# for the app's Jobs page (src/barstore/job_status.py)
mkdir -p data/jobs && echo "{\"finished_at\": \"$(date -u +%Y-%m-%dT%H:%M:%S+00:00)\"}" > data/jobs/weekly.json

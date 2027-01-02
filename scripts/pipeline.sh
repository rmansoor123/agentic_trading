# Everything after the data update: reports, indicators, leads, ledger. Sourced by
# run_eod.sh (evening, as soon as EODHD has the day) and run_nightly.sh (6 AM, only when
# the evening run did not complete). Expects the caller's cwd, .env and $LOG. Sets
# PIPELINE_FAILED=1 when a step the leads or the ledger depend on fails, so the evening
# run does not mark itself done and the 6 AM run rebuilds.
PIPELINE_FAILED=
# market value and price ratios of every company at tonight's close
.venv/bin/python scripts/refresh_company_values.py >> "$LOG" 2>&1 \
  || echo "WARNING: company values not updated (the previous ones stay)" >> "$LOG"
.venv/bin/python scripts/refresh_report.py       >> "$LOG" 2>&1
.venv/bin/python scripts/precompute_indicators.py >> "$LOG" 2>&1 || PIPELINE_FAILED=1
# /market page: ETF returns + SPY attribution by sector and stock
.venv/bin/python scripts/precompute_market_map.py >> "$LOG" 2>&1
# Market View data: macro series (FRED, EODHD fallback), breadth and industry indexes for
# the last 260 sessions. Feeds rs_vs_industry_63 in the lab leads; a failure keeps the
# stored copy and never fails the pipeline.
.venv/bin/python scripts/update_macro.py all >> "$LOG" 2>&1 \
  || echo "WARNING: macro update failed (stored Market View data kept; next run retries)" >> "$LOG"
# the macro view on the closing prices (the morning run adds pre-market prices and news)
.venv/bin/python scripts/precompute_morning.py --once --macro-only >> "$LOG" 2>&1 \
  || echo "WARNING: macro view failed (page keeps the previous one)" >> "$LOG"
# idea book: score the user's own ideas at their 1/2/3/5/10-day checkpoints
.venv/bin/python scripts/update_ideas.py          >> "$LOG" 2>&1
# horizon-declared metrics for buckets 2-7 (setup detection + composite input)
.venv/bin/python scripts/precompute_metrics.py    >> "$LOG" 2>&1 || PIPELINE_FAILED=1
# the industry view, trending stocks and index correlation: need tonight's industry indexes and stock indicators
.venv/bin/python scripts/precompute_morning.py --once --industries-only >> "$LOG" 2>&1 \
  || echo "WARNING: industry view, trending stocks or correlation failed (pages keep the previous ones)" >> "$LOG"
# the Screener page: 16 built-in screens on tonight's prices and the companies' filings
.venv/bin/python scripts/precompute_screens.py    >> "$LOG" 2>&1 \
  || echo "WARNING: screens failed (page keeps the previous ones)" >> "$LOG"
.venv/bin/python scripts/precompute_themes.py     >> "$LOG" 2>&1 \
  || echo "WARNING: themes failed (page keeps the previous one)" >> "$LOG"
.venv/bin/python scripts/precompute_portfolio.py  >> "$LOG" 2>&1 \
  || echo "WARNING: portfolio failed (page keeps the previous one)" >> "$LOG"
# data health (src/barstore/health.py): a critical shift in a metric stops here — yesterday's
# leads, ledger and book stay up, the run is not marked done and the 6 AM run retries.
# A real shift is accepted with: scripts/check_health.py --accept
.venv/bin/python scripts/check_health.py          >> "$LOG" 2>&1
if [ $? -eq 2 ]; then
  echo "DATA HEALTH CRITICAL — leads not rebuilt (see data/health/latest.json)" >> "$LOG"
  PIPELINE_FAILED=1
  return 0 2>/dev/null || exit 0
fi
# horizon-bucket leads: setup detection -> trade construction -> sizing -> gating
.venv/bin/python scripts/precompute_leads.py      >> "$LOG" 2>&1 || PIPELINE_FAILED=1
# lab leads: long/short per bucket from the signals the signal lab validated (lab Phase 3)
.venv/bin/python scripts/precompute_lab_leads.py  >> "$LOG" 2>&1 || PIPELINE_FAILED=1
# conviction (0-100) on every lead, long and short, and the combined playbook for Horizons
.venv/bin/python scripts/precompute_conviction.py >> "$LOG" 2>&1 || PIPELINE_FAILED=1
# evidence ledger: journal today's leads, stamp outcomes on older ones
.venv/bin/python scripts/update_ledger.py         >> "$LOG" 2>&1 || PIPELINE_FAILED=1
.venv/bin/python scripts/precompute_scored_leads.py >> "$LOG" 2>&1
# the home page: the one list (strongest tested shorts, rule frozen) and its record
.venv/bin/python scripts/precompute_focus.py      >> "$LOG" 2>&1 \
  || echo "WARNING: focus list failed (home page keeps the previous list)" >> "$LOG"
# practice trades on the one list: log it once before it trades, refresh every result
.venv/bin/python scripts/precompute_practice.py   >> "$LOG" 2>&1 \
  || echo "WARNING: practice trades failed (page keeps the previous results)" >> "$LOG"
# practice trades on two unproven ideas, both sides: dip buys and ETF pairs
.venv/bin/python scripts/precompute_practice_plans.py >> "$LOG" 2>&1 \
  || echo "WARNING: practice plans failed (page keeps the previous results)" >> "$LOG"
# Daily Book on probation: today's hedged 100/100 book, journaled and scored (spec
# 2026-12-19-daily-book-design.md addendum 2). A candidate, not an input to the ideas, so
# a failure never fails the pipeline.
.venv/bin/python scripts/precompute_book.py       >> "$LOG" 2>&1 \
  || echo "WARNING: Daily Book build failed (probation tracker; next run retries)" >> "$LOG"
# the same book as a paper account with costs, borrowing and order limits
.venv/bin/python scripts/precompute_book_account.py >> "$LOG" 2>&1 \
  || echo "WARNING: Daily Book account failed (page keeps the previous one)" >> "$LOG"
# stocks already running (watchlist, not a signal) and headlines for them and the one list
.venv/bin/python scripts/precompute_watchlist.py  >> "$LOG" 2>&1 \
  || echo "WARNING: running watchlist failed (page keeps the previous one)" >> "$LOG"
# big moves of the last session, the news behind them and what moves like them did next
.venv/bin/python scripts/precompute_movers.py  >> "$LOG" 2>&1 \
  || echo "WARNING: news movers failed (page keeps the previous one)" >> "$LOG"
# the morning plan: at most three buys and three shorts from the lists above, written down before they trade
.venv/bin/python scripts/precompute_plan.py  >> "$LOG" 2>&1 \
  || echo "WARNING: morning plan failed (page keeps the previous one)" >> "$LOG"
# the Trading system page: trends over 1 to 12 months and today's leads with every check behind them
.venv/bin/python scripts/precompute_system.py  >> "$LOG" 2>&1 \
  || echo "WARNING: trading system failed (page keeps the previous one)" >> "$LOG"
# waves of every stock, industry and fund, in five lengths
.venv/bin/python scripts/precompute_waves.py  >> "$LOG" 2>&1 \
  || echo "WARNING: waves failed (page keeps the previous ones)" >> "$LOG"
# every strategy: today's stocks each way and its whole record
.venv/bin/python scripts/precompute_strategies.py  >> "$LOG" 2>&1 \
  || echo "WARNING: strategies failed (page keeps the previous ones)" >> "$LOG"
# the lead journal: tonight's features of every stock, every lead written down before it trades, and what became of the earlier ones
.venv/bin/python scripts/precompute_journal.py  >> "$LOG" 2>&1 \
  || echo "WARNING: lead journal failed (page keeps the previous one)" >> "$LOG"
.venv/bin/python scripts/precompute_intel.py  >> "$LOG" 2>&1 \
  || echo "WARNING: ranked opportunities failed (page keeps the previous ones)" >> "$LOG"
# the prediction layer: every stock scored and written down before it trades, the lists of 20, and what became of the earlier ones
.venv/bin/python scripts/precompute_quant.py  >> "$LOG" 2>&1 \
  || echo "WARNING: predictions failed (page keeps the previous ones)" >> "$LOG"
# the opportunity board: four engines, leads with a plan for each, written down before they trade, and what became of the earlier ones
.venv/bin/python scripts/precompute_board.py  >> "$LOG" 2>&1 \
  || echo "WARNING: opportunity board failed (page keeps the previous one)" >> "$LOG"
# the register: every module's leads in one form with the evidence behind each strategy, written down before the next open; and what became of earlier ones
.venv/bin/python scripts/precompute_registry.py  >> "$LOG" 2>&1 \
  || echo "WARNING: register of opportunities failed (page keeps the previous one)" >> "$LOG"
# coverage guardrail: alert (non-fatal) if the store falls behind the authoritative
# symbol list, so a gap like the RBLX/SNOW miss can never sit silent again.
# threshold 300 reflects ~227 closed-end funds/preferreds in the CEF/preferred tail
.venv/bin/python scripts/audit_coverage.py --max-missing 300 >> "$LOG" 2>&1 \
  || echo "WARNING: coverage audit failed — run scripts/ingest_missing.py" >> "$LOG"

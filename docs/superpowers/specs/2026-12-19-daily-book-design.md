# Daily Book — design (approved 2026-12-19)

**Status:** user decisions recorded 2026-12-19 (100 per side, lab-scored stocks only). Draft written 2026-12-19 while Market View and Flow were building. Approved; implementation starts after Market View merges, because the inputs it consumes (regime, industry ranking, leader and flow
signals) come from those two branches.

## Problem

The system produces individual ideas, mostly shorts. The tested shorts beat the S&P
(+2.2% to +2.8% at the planned exit for all-stock 1-3 day shorts), but every idea carries
the market's move, so a broad rally (Dec 17 +3.2%, Dec 18 +1.1%) makes the whole list
lose cash together. The user's goal is a platform that is positive on most days and
almost every month. Consistency comes from the portfolio, not the pick.

## What it is

Each evening, turn that day's evidence into one long/short book of relative weights
(no account size, no dollar amounts), and track its daily P&L as the platform's
headline number.

1. **Score.** One composite score per stock per horizon, from every lab signal
   (passing and near-passing), combined by a pre-registered rule (equal-weight of
   standardized signal ranks within signal family, families capped so one family
   cannot dominate — the reversal_* cap noted in Phase 1). No fitting on the test period.
2. **Select.** Longs = top of the composite, shorts = bottom, **100 names per side**
   (user decision), **lab-scored stocks only** — the legacy setups are not in the book
   (user decision). Eligible universe = lab universe (all / large-cap variants reported
   separately).
3. **Weight.** Equal or conviction-tilted weights within each side; caps per name and
   per sector; sector-neutral variant reported alongside.
4. **Hedge.** Net exposure set by the Market View regime: beta-neutral by default,
   leaning net long in risk-on and net short in risk-off only if the macro lab shows
   regime odds that pass. Hedge instruments: the long side itself, SPY, or sector ETFs.
5. **Tilt.** Industry ranking from the industry-rotation lab, applied only if it passes.
6. **Leaders filter.** Never short a market leader, if the leader-filter study passes.

## Replay (the research check)

- Daily rebalance on the existing lab panel (point-in-time, next-open entry, same
  conventions as the signal lab), 13 years by default, longer when memory allows.
- Train/test split: every choice (signal set, book size, caps, hedge rule) made on the
  earlier years only; verdict on the untouched later years.
- Report: % positive days / weeks / months, longest losing streak, worst month,
  annualized return and Sharpe of the book, net beta, contribution by side, by family,
  by sector; up-market vs down-market split; comparison with the unhedged idea list.
- Pass bar (pre-registered): positive in ≥ 55% of test days and ≥ 75% of test months,
  test Sharpe ≥ 1.5, positive in both up and down markets.

## Live

If it passes: built nightly after conviction, journaled like the ideas, scored daily,
and shown on Horizons as "Today's Book" with the track record (daily P&L, positive-day
and positive-month rates).

## Nothing is replaced (user requirement)

The book is an additional layer. Everything built so far keeps running and keeps its
place in the app: per-persona long and short ideas for every style (buckets 0-7,
including the legacy setups and the Live page for day trading), conviction scores and
their track record, the Market View (macro regime, industries), flow data, and the
intraday lab. The platform's layers: ideas by persona -> Market View -> Daily Book.

## Sector-neutral vs not (user decision)

Report both variants side by side in every replay and in the live track record; the one
with the better test-period result is shown as the default "Today's Book", the other one
tab away.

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

## Addendum — pre-registered replay rules (written before the first run, 2026-12-19)

Everything below is fixed before any replay result is seen.

**Dates.** The lab panel's 13 years (same loader as `run_signal_lab.py`). Train = sessions
before 2022-01-01; test = 2022-01-03 onward (about 5 years). Signal statistics read only
train dates whose 5-day forward window ends before 2022 (10-session embargo).

**Signal selection (train only).** Candidates: every signal in the lab's full registry
(price/volume, lottery, liquidity, leaders, and event families whose backfill is
complete — the same rule as the weekly lab) plus the flow metric
`short_of_consolidated_5` (orientation -1, from 2018-08 when FINRA data starts).
Orientation is the declared one, never flipped. For each candidate, the long-minus-short
leg spread (top fifth minus bottom fifth, each vs the ranked-set mean, the lab's legs) at
horizons 2 and 5 sessions is judged with the lab's `judge()` and a near-pass bar of
t >= 2.0 (other tests unchanged: >= 4 of 5 periods positive, positive in up and down
markets). A candidate enters the composite if it passes at either horizon. Selection is
done separately for each universe.

**Composite.** Per date, each selected signal's oriented percentile rank minus 0.5;
signals are averaged within their group, groups averaged equally. Groups = lab family,
except every `reversal_*` signal forms its own group "reversal" — so no family, and not
the reversal signals, can carry more than one group's weight. A stock needs at least half
of the groups present to be scored.

**Books** (one per universe — all stocks, $2B+ — and construction variant):
- Daily rebalance at the close; positions held from the next open to the following open
  (open-to-open return, the lab's next-open entry). Stock daily returns clipped to
  [-50%, +100%] (unrecorded corporate actions, as in the industry indexes).
- 100 longs (highest composite) and 100 shorts (lowest), equal weight: +1% each long,
  -1% each short.
- **Unconstrained:** at most 25 names per sector per side.
- **Sector-neutral:** each sector gets long and short slots in proportion to its share of
  that day's scored universe (largest-remainder allocation of 100); top/bottom within
  the sector.
- **Beta-neutral hedge:** SPY weight = -(sum of weight x 252-day beta), beta known on the
  day (missing beta = 1).

**Verdict** (per universe x variant, test period only): positive on >= 55% of days,
>= 75% of calendar months positive, Sharpe (daily mean / std x sqrt 252) >= 1.5, mean daily
return > 0 on both up-market and down-market days (lab regime: SPY 63-day return).

**Reported, not part of the verdict:** train-period metrics; long side, short side and
hedge contributions; unhedged short side alone (like today's idea list) and long side
alone; one book per group (composite of that group only); sector contributions; and two
labelled sensitivity variants — regime lean (SPY weight +0.20 in Market View risk-on,
-0.20 in risk-off) and industry tilt (an extra group: the stock's industry 6-1 month
momentum).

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

## Addendum 2 — probation tracking and replay v2 (written before any v2 run, 2026-12-19)

User decision 2026-12-19: do both.

### A. Probation (live tracking, starts tonight)

The first replay's books are tracked live even though none passed. They are labelled
**"Candidate — on probation"** everywhere they are shown, and they never feed the ideas or
the conviction score.
- Each evening after the ledger step, build today's book for both universes and both
  construction variants with exactly the replay's code: the signals chosen in the latest
  replay (`data/book/runs/<date>_chosen.json`), the same composite, construction and
  beta hedge, and the same panel gates. Default shown: all stocks, sector-neutral (the
  best test result).
- Journal every position (date, universe, variant, ticker, side, weight, plus the SPY
  hedge row) to `data/book/journal.parquet`; never rewrite a past day.
- Score each journaled day with the replay's return: next open to the open after, clipped
  to [-50%, +100%]. Record long, short, hedge and total per day in `data/book/track.parquet`.
- Horizons shows today's positions, the live record (days, cumulative return, % positive
  days and months, Sharpe so far) next to the replay's test-period numbers.
- Probation review after 60 live sessions: a variant earns "Live" if its live record has
  >= 55% positive days and a positive cumulative return; otherwise it stays on probation.
  The live bar can't change the replay verdict, and the replay verdict can't change it.

### B. Replay v2 — what changes

Same data, dates, train/test split (test 2022-01-03 onward), embargo, candidates, returns,
100 per side, equal weight, beta hedge and pass bar as the first addendum. **Caveat,
recorded now:** the v2 changes are motivated by the first replay's test results (industry
tilt helped; shorts lost money in 2014-21), so the test period is no longer untouched for
v2. The live probation record is therefore the deciding evidence for any v2 book.

Three constructions of the score, each run with both variants (unconstrained,
sector-neutral) in both universes:

1. **v2_industry** — the first replay's selected signals plus an always-on "industry"
   group: the stock's industry 6-1 month momentum (orientation +1). Same as the first
   replay's industry-tilt sensitivity book; it is repeated here as the reference.
2. **v2_sided** — side-specific selection, so the long side gets its own evidence. For
   every candidate, the long leg (top fifth vs ranked-set mean) and the short leg (bottom
   fifth, sign-flipped) are judged separately on train with the near-pass bar (t >= 2.0,
   >= 4 of 5 periods positive, positive in up and down markets) at horizons 2 and 5. The
   long composite uses the long-leg passes, the short composite the short-leg passes (same
   grouping, group-equal averaging and half-the-groups rule). The industry group is added
   to both. Longs = top 100 of the long composite, shorts = bottom 100 of the short
   composite. If a side has no passing signal, that side uses the first replay's composite.
3. **v2_sided_gated** — v2_sided plus an industry gate that fixes the shorts' bull-market
   drag: per date, rank each stock's industry momentum within its sector (percentile).
   Longs only from the stronger half (percentile > 0.5); shorts only from the weaker half
   (<= 0.5). There is no gate for a stock whose industry momentum is missing, or a sector
   with fewer than two industries scored that day. Sector-neutral slots are allocated as
   before; a sector with too few eligible names on a side leaves its slots unfilled, and
   the side is re-weighted equally over the names it holds.

**Verdict.** Each of the 6 books per universe gets the first addendum's pass bar on test.
Because six are tried, a book is **promoted** only if it also has train Sharpe >= 1.0. A
promoted book joins the probation tracker beside the first candidate. Promotion never
skips probation.

## Addendum 3 — replay v3: earnings-trend signals on the long side (written before any v3 run, 2026-12-23)

**Question.** Does adding `beat_streak` to the long side improve the current book (v2_industry)?
The long side is the weak one: 14.9%/yr of the test-period 38.4% (all stocks, sector-neutral).

**Caveat, recorded now.** `beat_streak` and `sue_yoy` were found on 2026-12-21 with all 13
years, so the test years are not untouched for them. Two guards: the signal must earn its
place on the train years alone (gate below), and live probation stays the deciding evidence.

**Unchanged.** Dates, split (test 2022-01-03 onward), 10-session embargo, returns and clipping,
100 per side, equal weight, beta hedge, both universes, both constructions, and the signals
the first replay chose (`2026-12-18_chosen.json`; nothing is re-selected).

**Books.** The short composite is always the current book's (chosen signals + industry group).
Only the long composite changes, and new signals join the existing "earnings" group, so
earnings still carries one group's weight:
1. `current` — v2_industry, rebuilt on the same data as the reference.
2. `v3_beat` — long composite + `beat_streak`.
3. `v3_trend` — long composite + `beat_streak` + `sue_yoy`.

**Primary test (one):** `v3_beat`, all stocks, sector-neutral. Every other v3 book is
information only and cannot be promoted.

**Gate (train only).** `beat_streak`'s long leg passes the near-pass bar (t >= 2.0, >= 4 of 5
periods positive, positive in up and down markets) at horizon 2 or 5, all stocks.

**Verdict.** `v3_beat` is promoted only if all hold:
- the gate passes;
- it meets the first addendum's pass bar on test, with train Sharpe >= 1.0;
- it beats `current`: higher Sharpe in train and in test, and the daily difference
  (v3_beat - current) has a Newey-West t >= 2.0 (lag 6) over train and test together.

Promoted means it joins the probation tracker beside the current book with its own 60-session
review. It does not replace the default. If it is not promoted, the live book is unchanged.

### Result (run 2026-12-23, `data/book/runs/2026-12-23_v3.md`)

**Not promoted.** `v3_beat`, all stocks, sector-neutral vs `current`:

| | Train Sharpe | Test Sharpe | Test days + | Test months + | Test long side |
|---|---|---|---|---|---|
| current | 1.40 | 1.94 | 55.6% | 75.0% | 14.7%/yr |
| v3_beat | 1.35 | 1.97 | 56.7% | 75.0% | 15.3%/yr |

The gate passes (long leg t 2.23 on train, horizon 2) and so does the test pass bar, but the
train Sharpe is lower than the current book's and the daily difference has t 0.23. `v3_trend`
(information only) differs by t 1.33. In large caps no v3 book differs from current by more than
|t| 0.7. The live book is unchanged.

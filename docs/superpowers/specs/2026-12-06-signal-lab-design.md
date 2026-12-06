# Signal lab — per-bucket, long and short, validated signals

**Status:** design approved in conversation 2026-12-06; awaiting review of this document.
**Approach:** A (scorecard of signals with a fixed pass bar, equal-weight combination).
Approach B (a learned model per bucket) is a later stage built on this harness.

## Why

The live ledger (Aug 28 - Dec 3 2026, 7,661 leads) shows no bucket with an edge: buckets
2/4/7 roughly match the average stock, buckets 5-6 pick losers, every lead is long. The
setups and composites were built before anything proved they predict returns. The lab
inverts that order: a signal feeds leads only after it passes a fixed out-of-sample bar,
separately for each holding-period bucket and each side.

The product serves traders with different styles, so every bucket is optimised on its own
terms. Buckets 0-1 (intraday) join when intraday data exists.

## 1. Signal library

A **signal** is a deterministic function of point-in-time data on date *t* that yields one
value per ticker, registered with:

| field | meaning |
|---|---|
| `name` | unique id |
| `family` | price_volume, earnings, insider, lottery, liquidity, sentiment, relative |
| `orientation` | +1 if a higher value is expected to outperform, -1 if to underperform. Declared from economics, never fitted. |
| `requires` | data tables it reads (bars, earnings, insider, sentiment) |
| `compute(panel, date)` | vectorised over the cross-section |

Families:

| family | signals | expected use |
|---|---|---|
| price_volume | the ~75 stored metrics, de-duplicated using the redundancy table in `docs/DECISIONS.md` (`dist_52w_high` = `drawdown_from_high`; DI family ~ RSI; `atr_pct` ~ `realized_vol`) | both |
| earnings | last surprise %, days since report, report-day gap | long beats, short misses |
| insider | net open-market purchases 30/90d (by filing date), number of distinct buyers | mostly long |
| lottery | max 1-day return over 21d, idiosyncratic vol (residual vs SPY, 63d), return skew | short |
| liquidity | log dollar volume, turnover | both |
| sentiment | 7-day mean news sentiment, news-count jump vs 60-day norm | both |
| relative | industry momentum, strength vs sector | both |

Existing bucket setups (`strong_close_continuation`, `oversold_bounce`,
`pullback_in_uptrend`, `momentum_continuation`, `base_breakout`) and the bucket 5-7
composites are registered as signals too and face the same bar. Setups are binary (fire
or not), so their long leg is "names where the setup fired" rather than a top 20%; a
short setup's leg is the names where it fired, scored as a short.

**Point-in-time rule.** Every row of new data carries the moment it became public:
earnings `report_date` + before/after market (an after-market report is usable from the
next session), insider filing date (not transaction date), sentiment date. A signal on
date *t* may only read rows public before the open of *t+1* (the entry). Static fields
joined on ticker (current market cap, current sector) may not be used as signal inputs
for history (`docs/DECISIONS.md`, 2026-09-08).

New tables (Parquet, append-only, in `data/`): `earnings.parquet`, `insider.parquet`,
`sentiment.parquet`.

## 2. Evaluation and the pass bar

**Horizons per bucket**

| bucket | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|
| main | 2d | 5d | 21d | 63d | 126d | 252d |
| robustness | 1d, 3d | 3d, 10d | 10d, 30d | 42d, 90d | 90d, 180d | 180d |

**Measurement** for each (signal, bucket, side):
- Universe per date: price >= $5, 20-day dollar volume >= $1M.
- Rank by `orientation x value`. Long leg = top 20%; short leg = bottom 20%.
- Leg return = equal-weight mean forward return (entry next open, exit at horizon)
  minus the universe equal-weight mean that day. Short leg excess is sign-flipped so a
  win is positive. SPY-relative figures are reported alongside.
- Forward returns winsorised at the 1st/99th percentile per date.
- Daily series of leg excess; t-statistic with Newey-West standard errors, lag = horizon.

**Pass bar** (all four):
1. Five chronological periods over >= 5 years (>= 10 years for buckets 6-7 where the
   data allows), with a gap of horizon + 5 days at each boundary so no forward-return
   window spans two periods. Leg excess > 0 in >= 4 of 5 periods. Nothing is fitted in
   approach A (orientation is declared), so every period is out of sample; approach B,
   which fits, uses a true purged walk-forward (`walkforward.py`).
2. Pooled out-of-sample t >= 3.0 (multiple-testing allowance: hundreds of
   signal x bucket x side tests).
3. Same sign in up-market and down-market dates, each with >= 60 dates. A date is
   "up" when SPY's trailing 63-day return on that date is positive, "down" otherwise.
4. Not redundant: if two passing signals in a bucket/side correlate > 0.8 (mean
   cross-sectional rank correlation), keep the one with the higher t.

**Status** per (signal, bucket, side): `candidate` -> `validated` -> `live` -> `demoted`.
A validated signal goes live automatically. Demotion: 63-day rolling live t-stat of leg
excess < -2. Every status change is appended to `data/lab/status_log.parquet` with the
evidence that triggered it.

## 3. From signals to leads

Daily, per bucket and side:
1. Universe gate as above.
2. Score = equal-weight mean of the percentile ranks (0-1, oriented) of that
   bucket/side's live signals. A ticker missing more than half of them is skipped.
3. Top 20 (configurable), per-sector cap from `leads.py`.
4. Trade levels from the bucket's existing ATR stop/target bands; mirrored for shorts
   (stop above, target below); R:R.
5. Explanation: each contributing signal with the ticker's percentile.

A ticker may appear in several buckets. Long in one bucket and short in another is
shown with a "horizons disagree" flag.

Every lab lead is journaled in the existing ledger with `side`, contributing signals and
`lab_version`. Legacy setups/composites continue to be journaled with `source=legacy`
but are no longer shown as leads. A bucket/side with no live signal shows
"No validated signal yet".

Pairs (later) reuse the scores: long a top-ranked, short a bottom-ranked name in the same
industry. Approach B (later) replaces step 2 with a model under the same bar.

## 4. Surfaces, jobs, build order

**`/lab` page:** signal x (bucket x side) matrix with status and out-of-sample t; signal
detail (fold results, up/down market, decay across horizons, quintile returns,
correlations, live track record); bucket summary; run info (last run, tests counted).

**Horizons page:** Long / Short tabs per bucket, explanations, trade levels.

**Jobs:**
- One-time backfill: earnings (calendar endpoint, 2010+), insider transactions (by date
  range), sentiment (per ticker, from first available, ~2018).
- Nightly (`run_nightly.sh`): new earnings/insider/sentiment; today's signal values;
  lab leads per bucket/side; journal; live tracking and demotion.
- Weekly (`run_weekly.sh`): full historical evaluation; status refresh; dated run summary
  in `data/lab/runs/`.

**Build order:**
1. Harness on existing data — registry, per-bucket/side evaluation, pass bar, results
   tables; price/volume metrics plus lottery and liquidity signals derivable from bars.
   Output: the first scorecard. Leads unchanged.
2. New information — earnings, insider, sentiment ingestion, backfill, signals; re-run.
3. Leads — lab long/short lists per bucket, ledger provenance, legacy to background,
   Horizons Long/Short tabs.
4. `/lab` page, nightly live tracking and demotion.

Later: approach B (model per bucket), pair trades, options data, intraday buckets 0-1.

## Success measure

Not a backtest number. Over a full quarter of live leads: in at least two or three
buckets, on at least one side, lab leads beat the average stock with live t >= 2.

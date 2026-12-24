# Long signals for 1–6 month holds — pre-registration (2026-12-24)

**Why.** Buckets 5–7 longs come from a composite that trails SPY live, and no long signal passes
the lab at those horizons (DECISIONS 2026-12-24). This round tests eight new ideas.

**Rules (fixed before any result).**
* The signal lab's machinery and pass bar, unchanged: top-quintile leg vs the average ranked
  stock, size-corrected Newey–West t >= 3, >= 4 of 5 periods positive, positive in up and down
  markets, 13 years, robustness horizons, redundancy pruning.
* The question is the LONG leg in buckets 4, 5 and 6 (21, 63, 126 sessions), in all stocks and
  large caps ($2B+): 8 x 3 x 2 = 48 tests. Other buckets and shorts are printed, not claimed.
* `mean_vs_spy` is reported beside every result. A pass that trails SPY is reported as such.
* Orientation is declared here and never flipped. No candidate is redefined after results.
* A pass is proposed for the weekly lab catalog in a follow-up the user approves. Nothing
  changes the live leads in this round.

## Candidates

| # | Name | Definition | Orientation | Source |
|---|---|---|---|---|
| 1 | opportunistic_insiders | distinct insiders buying in the last 90 days, ignoring an owner's purchase in a calendar month in which they also bought that stock a year earlier | +1 | Cohen, Malloy & Pomorski 2012 (simplified routine test) |
| 2 | officer_buying | distinct buyers in 90 days whose filing says Officer | +1 | insiders closest to operations know most |
| 3 | earnings_trend | mean sue_yoy over the last 4 reports (>= 3) | +1 | Akbas, Jiang & Koch 2017 |
| 4 | earnings_acceleration | sue_yoy minus the previous report's | +1 | He & Narayanamoorthy 2020 |
| 5 | earnings_yield | sum of the last 4 reported EPS / split-adjusted close; the 4 reports within 400 days | +1 | Basu 1977 |
| 6 | value_and_momentum | mean percentile rank of earnings_yield and mom_12_1 | +1 | Asness, Moskowitz & Pedersen 2013 |
| 7 | confirmed_surprise | mean percentile rank of sue_yoy and earnings_reaction | +1 | Brandt, Kishore, Santa-Clara & Venkatachalam 2008 |
| 8 | tight_after_beats | mean percentile rank of tight Bollinger bands vs own history and beat_streak | +1 | volatility contraction x drift |

**Not blind.** Candidates 1, 2 and 8 are refinements of signals that came closest in earlier runs
on this same history (insider_buying bucket 5 t 2.10, bands_tight bucket 5 t 2.71, beat_streak).
A narrow pass from one of them is weaker evidence than its t suggests.

Point-in-time: earnings from their `avail` session, carried 95 days; insider buys from the filing
date; names outside insider coverage are blank. Reported EPS and the close are both on today's
split basis.

## Output

`scripts/run_long_lab.py --set hold` -> `data/lab/runs/<date>_long_hold.*` and
`data/lab_large/runs/<date>_long_hold.*`. No API calls.

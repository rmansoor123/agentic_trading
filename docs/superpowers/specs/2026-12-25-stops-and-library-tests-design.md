# Stops on the one list, bigger names, and six library strategies (2026-12-25)

Written before any of these results was seen. The frozen one-list rule does not change either way.

## 1. Stops (`scripts/run_stop_study.py`)
The home-page rule replayed over 13 years (10 strongest 5-session shorts, next open to close 5). Each
trade also exits when the stock trades 10%, 20%, 30% or 50% above the entry: at the stop price, or at
the open when it opens beyond it. Daily bars, so a stop hit on the entry day counts.
**Useful** = keeps at least 80% of the no-stop gain against SPY in BOTH 2020-22 and 2023-26, and cuts the
worst list's loss at least by half. If several are useful, the widest.

## 2. Bigger names, same rule
The 10 strongest among stocks trading $20M+ and $50M+ a day (point in time), because tiny names may not
be available to short. Judged with the lab bar against SPY and against the average stock.

## 3. Library strategies (`scripts/run_library_batch.py`), stocks $5+ and $5M+/day, 2013 onward
Stocks, lab bar (t >= 3, 4 of 5 periods, up and down markets) against the average eligible stock:
- *Pre-earnings run-up:* buy the open 5 sessions before a report session, sell the close before it.
- *Seasonal pattern:* each month, the fifth of stocks with the best average return in that calendar
  month over the previous 5+ years.
- *Long-term reversal:* each month, the fifth with the worst return from 60 to 13 months ago; held a month.

Index and ETFs, compared with simply holding, whole history available, t >= 3 and same sign in both halves:
- *Turn of the month (SPY):* average day in the last session plus first three, against other days.
- *Overnight (SPY):* close-to-open against open-to-close.
- *Trend following (ETFs):* SPY, EFA, EEM, IEF, TLT, GLD, DBC, VNQ; hold each while its 12-month return is
  positive, else cash (no return); equal weights, monthly, against always holding all of them. Judged on return per unit of
  risk (Sharpe) in both halves as well, since the claim is less risk rather than more return.

Nine questions with several cells: one lucky pass at t 2 is expected, at t 3 it is not.

**Correction after the first stop run.** Its worst trade (-1,995%) was AIFU, whose 1-for-20 reverse split
was recorded a day late. Trades whose overnight gap matches a split recorded within a week, or sits on
a bar with no volume, are now dropped from every variant (`barstore/lab/bad_prices.py`). Large moves
with no such evidence stay. The bar and the variants are unchanged. The same filter is applied to the
overreaction checks, and the pre-earnings test is also shown against SPY.

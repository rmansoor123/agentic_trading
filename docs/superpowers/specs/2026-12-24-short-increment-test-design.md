# Does "wide bands after misses" add to the live shorts? — pre-registration (2026-12-24)

**Why.** tight_after_beats passed SHORT (its low end: wide Bollinger bands for the stock's own
history, few or no earnings beats) in three cells of the 2026-12-24 long-hold run, where shorts
were printed but not claimed: all stocks bucket 2 (t 3.41), all stocks bucket 4 (t 3.15), large
caps bucket 4 (t 3.26). Half of it is beat_streak, which is already a live short in some cells.
A signal that only repeats the earnings-miss shorts must not get its own vote.

**Not blind.** The three cells were chosen because they passed on this same history. This test can
reject the signal; a pass says "not redundant", and is not independent confirmation of the edge.

## Rules (fixed before any result)

Panel, universe gates, 13 years, winsorising, size-corrected t and regimes: the signal lab's,
unchanged. Cells: the three above, no others. Candidate: `tight_beats`, unchanged. In each cell
all three must hold:

1. **Not a copy.** Mean rank correlation with every signal live on the short side of that cell is
   at most 0.8 (the lab's own redundancy rule).
2. **Beyond earnings misses.** Each date, stocks are split into five groups by the mean percentile
   rank of eps_surprise and beat_streak. Inside each group the candidate's lowest fifth is compared
   with that group's average stock; the five excesses are averaged equally. That series must pass
   the lab's full bar: t >= 3, >= 4 of 5 periods positive, positive in up and down markets.
3. **Better short list.** The live short score of the cell (signal percentiles averaged within a
   family, then across families, as in lab_leads.score_side) is built without and with the
   candidate, which gets its own family (`combo`). The fifth with the highest score is the short
   list. New minus old, date by date: t >= 2, >= 4 of 5 periods positive, positive in up and down
   markets. The top 20 names under the live cap of 3 per sector must also not be worse on average.

Test 3 uses t >= 2 because it compares two overlapping lists on a yes/no change, not a search.

Live shorts used (weekly run 2026-12-21, frozen here):
* all, bucket 2: reversal_1d, 3d, 5d, 10d, mfi_reversal, max_daily_return, return_skew,
  earnings_surprise, beat_streak
* all, bucket 4: reversal_1d, 3d, 5d, mfi_reversal
* large, bucket 4: reversal_3d, earnings_surprise, beat_streak

Reported but not deciding: the same as test 2 with bands_tight_vs_history (squeeze_percentile)
as the control, which shows whether wide bands alone explain it.

A cell that passes is proposed for the weekly catalog in a follow-up the user approves. Nothing
changes the live leads in this round. A failure is final for this signal and cell.

Output: `scripts/run_increment_test.py` -> `data/lab/runs/<date>_increment.json`. No API calls.

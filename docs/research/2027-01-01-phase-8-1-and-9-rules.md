# Phase 8.1 and 9: rules, written before any result (2027-01-01)

Request: `2027-01-01-user-phase-8-1-and-9.md`. Periods: 2017 to 2020 and 2021 to 2026; whatever is learned starts in 2018. **Both have been looked at many times.** They are development evidence. Only records written before the next open confirm anything.

## Part A. Phase 8.1

1. **What was written.** The log of evenings is the only word on it. All files of an evening are placed first, its line last, each in one step and forced to the disk. Files without a line are never read; the next run moves them to `orphans/`. Before anything is added, files, log and money are checked: cash, costs, results and positions are worked out again from the entries. If they do not add up, nothing is added and the page says so. Same for the journal of opportunities.
2. **Outcome of a wave.** Entered at the next open as in `trade/follow.py` (not entered: no trade at that open, or opened more than the usual chase away). Then, day by day: open beyond a level counts at the open; both levels touched on one day count as the stop. Outcomes: *target* (one unit up), *stop* (three quarters of a unit down), *expired* (the whole time was seen, neither came), *left the exchange* (proven ending, neither came), *halted*, *unresolved* (no more prices, no proof), *doubtful price* before an outcome, *missing* (more than a fifth of the sessions without a price, neither came), *not over*, *not entered*. Right: target. Wrong: stop, expired, left the exchange. All others have no label. A touch before a halt or a doubtful price stands. Best and worst moves need the whole path.
3. **Board.** In each side, category and holding time the first 6 by rank are shown, and the first 6 that are ready. One stock can appear under several categories and holding times; it is one row in the list with its best one first. The accounts ask for candidates in the order of the board across categories (rule version 2, from the next evening on; orders of Dec 31 stay as written). One stock is held once in an account. Whole candidate list, rank, place and what was done are kept.
4. **Promotion is switched off.** The checks are shown; no strategy can be called validated by the program. The record of a strategy counts only opportunities written before the open with the same versions of strategy, plan, size, ranking, engines and costs. Nothing worked out later from revised prices counts.
5. **Repeatability.** Every study writes a manifest: fingerprints of its inputs, code, packages, settings. Two runs must agree in every byte. That shows a run can be repeated, not that its method is right.

## Part B. Momentum account (track A)

**Baseline, unchanged**: `book/account.py`, 50 names, 63 parts, one decision a day, equal sizes, limits 4% a name and 25% a sector, costs as in `lab/execution.py`.

- **Volatility-adjusted**: size of the whole book = 15% / yearly swing of the baseline's own last 126 daily returns, at most 1. Known at the close, traded at the next open. It moves only when it is off by 0.10 or more. 15% is the number already in `trade/portfolio.py`; 126 sessions is the window of the published method (Barroso and Santa-Clara). No other values are tried.
- **Risk-constrained**: a sector at most 15%; the whole book is cut back while the average beta of what it holds, times its size, is above 1.0 (beta known at the close). Same 0.10 step.
- **Random control**: 20 accounts in which the scores are dealt out again among stocks of the same day, sector, third of swings and third of size.
- **S&P 500**, and the S&P 500 at the size of the account each day.
- **Same average size**: the baseline at the constant average size of each variant, to tell a better book from more cash. Diagnostic, known only afterwards.

Also shown, not tested again: size by the swings of each stock (Phase 7, hypothesis 16), risk per trade and expected swing of the whole (Phase 7.1 accounts).

## Part C. Waves and momentum (track B)

Each day the 100 strongest momentum stocks that trade $20M. Forecast: the furthest move either way within h sessions, in percent. Learned each year on finished cases only (`quant/model.py`), nothing chosen. **Model A**: usual swing, 21-day swing, momentum, half-year return. **Model B**: A and the wave facts (chance of a large move, state of the wave, quiet, buying, volume, catalyst, fresh report, acceleration).

## Part D. Hedges (track C)

On the baseline's buys, all sized to take out **30% of each buy's beta**:
- **index**: the S&P 500 fund.
- **matched short**: for each buy, the weakest stock by momentum among those of its industry (five members or more, otherwise its sector) with $50M a day or more, size between a third and three times, beta within 0.5, easy to borrow, less than 10% sold short, and momentum in the lowest third of the day. None: the index takes its place, and that is counted. Opened and closed with its buy. Covered at the next open once it is two units (63 sessions) against us.
- **existing long/short**: the same scores, 50 a side, beta hedged, as in the Daily Book.
Costs of both legs and borrowing are paid. Hard case: borrowing at the hard rate, and every short recalled (covered at the open) after 21 sessions.

## Part E. Hypotheses, corrected together (Holm, 13)

Held: range above zero in both periods and corrected chance under 5%. Usable: held, and it makes money after costs in both.

1. Volatility-adjusted momentum pays better for its risk than the baseline (daily returns at equal swing). Holding more cash alone cannot make this true.
2. Risk-constrained momentum does.
3. The baseline makes more than the average of the 20 random controls.
4. to 6. Model B orders the furthest moves of the 100 stocks better than model A: 21, 42, 63 sessions.
7. Of the 100, the 50 with the largest forecast of B make more than the 50 with the largest of A, 63 sessions.
8. For the 50 strongest: a target at the distance forecast by B makes more than one at the distance forecast by A, 63, usual stop.
9. Holding each of the 50 for 21, 42 or 63 sessions, whichever has the largest forecast of B for its time, makes more a session against the average stock than always 63.
10. Sizes by one over the forecast of B pay better for their risk than by one over that of A.
11. Of the 50, those whose 63-session wave is in formation, ignition or acceleration make more than the others.
12. Baseline with the index hedge pays better for its risk than without.
13. The matched short pays better for its risk than the index hedge.

## Part F. Where a result comes from

Each day's result of an account is split without a remainder: market (beta times the S&P 500), sector (its average stock beyond the market), stock (the rest), of which sizes (against equal sizes of the same names); then prices at which was traded against the close, costs, borrowing. Momentum, size and swing factors are estimated over time on the stock part, and named as estimates.

## Part G. Forward

Five shadow accounts of $200,000, frozen now: baseline, volatility-adjusted, risk-constrained, index hedge, matched short. They buy at the open of Jan 4 what the frozen rules hold on the evening of Dec 31, and go on from there. That first list comes from a simulated past; everything after it is forward. They show whether the rules hold up; the hypotheses above are not decided by them before 60 evenings.

## Said more exactly before the first phase 9 result

- Matched short: up to three candidates per buy, weakest first; the first that the account does not hold already is taken. Its position counts in the 25% of its sector, as it would in a real account.
- "The largest forecast" (hypothesis 7) is the upper half of the 100. The holding times of hypothesis 9 are compared by result beyond the average stock, per session.
- Hypotheses 7 to 11 are judged on single trades started every day, not on an account; an account follows only if one of them holds.
- The waves of phase 8 were judged again (part A 2) before this commit; that result was known when the code of part C was written. Part C uses no outcome labels of phase 8, only its forecasts and states.

## Changed after the first run

- The hard case of part D had charged the S&P 500 fund the rate of a stock that is hard to borrow. Only stocks pay that now. No hypothesis uses the hard case; all 13 were decided before and are unchanged by it.
- Partners for a matched short were found for 11% of the strongest stocks, and 4% to 7% of the buys had one at a time. So hypothesis 13 compares two accounts that are nearly the same: it says little about matched shorts. The conditions were not loosened afterwards.

Found by an independent review before the first live evening of the five followed accounts; no study number changes:
- The size also returns to 1 from anything above 0.90, not only after a step of 0.10. The study ran like this and the followed accounts do the same.
- A followed account writes corrections when the price file learns of a split or dividend late. Evenings written after the open, and sessions caught up later, are counted apart: only evenings written in time count towards the 60.

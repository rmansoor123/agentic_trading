# Phase 4, first version (2027-01-01)

> **Corrected on 2027-01-02.** Dollars traded, company size and ratios to price were wrong before share splits. Not every number here was repeated. See `docs/PHASE_9_1_REPORT.md`, section 1. The text below is as it was written.

> **Corrected on the same day by Phase 4.1** (`docs/PHASE_4_1_REPORT.md`). The conclusions stand, several numbers below do not, above all the Daily Book since 2022. Read the numbers there.

Request: `docs/research/2027-01-01-user-phase-4-mvp.md`. Rules, written before any result: `docs/research/2027-01-01-phase-4-rules.md` (changes after a result are listed at its end).
Learned on 2014 to 2020, checked on 2021 to 2026 (Daily Book: 2014 to 2021, 2022 to 2026). These later years were looked at in earlier phases, so they can contradict a finding but not prove one. Only the forward journal, since 2026-12-30, is independent.

## The answer
**No reliable edge was found.** No strategy, setup, stage, catalyst, condition or combination made money after costs and led the average stock in both periods. What the system can do is say how much a stock is likely to move and how far it may fall. It cannot say which way.

## 1. Wave Intelligence 2.0
Page: **Strategies and lab → Waves**. Code: `intel/answers.py`, `intel/research.py`, `scripts/run_phase4_waves.py`.

A large wave: 10% in 5 sessions up to 60% in 252, and at least twice the stock's own usual distance beyond the market's part.

| Question | Right order in the check years, 5 to 126 sessions | Against its simple rule |
|---|---|---|
| Large move, either way | 62% to 69% | better |
| Up rather than down | 50% to 52% | not better; six-month return alone had 50% to 60% |
| Size of the largest move | 54% to 57% | better |
| How late it comes | 51% to 53% | better up to 63 sessions, but tiny |
| A better price first | 53% to 56% | better |
| How far it falls on the way | 71% | slightly better |
| How far it rises on the way | 63% to 68% | slightly better up to 63 sessions |

252 sessions: same picture, few separate years.

- **Detection.** Formation finds 85% of one-month waves four sessions after their start, with 68% of the move ahead. But only 2.3% to 2.5% of its signals are followed by one, no more than on any day. It finds waves because it signals often.
- **Falls give more warning than rises.** In waves of 63 and 126 sessions, an expanding fall was followed by a large one 5.4% to 5.9% of the time against 2.7% to 3.1% on any day; also true in the learning years (6.4% to 7.2% against 4.1%). By then 15% to 18% of the move is left.
- **Winners against others.** Stocks before a large fall were already weak: 5 to 10 places of 100 lower in strength, in both periods. Before a large rise of 63 or 126 sessions, strength was at most 4 places higher; before one of 21 sessions, slightly lower. Formations that failed looked like those that succeeded.
- **Stages and catalysts.** Of 736 combinations with enough cases, 0 led after costs in both periods, 104 were behind in both.
- **Similar past cases** (200 nearest): returns in the right order 50% to 52%, large moves 55% to 62%. Ranges meant to hold 80% held 68% to 71%.

## 2. Conditional strategy matrix
Page: **Strategies and lab → Conditions**. Code: `intel/matrix.py`, `scripts/run_phase4_matrix.py`.

40 strategy sides and 48 setups under 24 conditions: 2,268,111 trades, 1,951 combinations with enough trades.

- 34 looked good in the learning years. With conditions dealt out at random, 21 to 35 did. 16 of the 34 were ahead again, **none** passed the correction.
- 575 clearly lose money, 1,376 are inconclusive, 0 are positive. Of the 88 rules as a whole: 31 lose money, 55 inconclusive, 2 too few. The verdicts are about the rule as written, not about its family; nothing was deleted.
- **All ten hypotheses fail**, including "a setup works better when two strategies agree" and "trends work better with the market behind them".
- **Ranking an evening's setups:** no wave answer and no average of them sorted beyond luck. Dollars traded did, mostly because large stocks cost less to trade. Two agreeing strategies helped a little in trades of 5 and 21 sessions, and the chosen trades still lost money or were within luck.
- **Pairs:** 134 repeat each other, 528 contradict each other, **0** complement each other. A first run said 161; it had counted signals that came after the entry, and was thrown away.

## 3. Daily Book as an account
Page: **Strategies and lab → Daily Book account**, with equity curves against the S&P 500 fund and the average stock. Code: `book/account.py`, `scripts/run_book_account.py`.

$200,000, whole shares, at most 1% of a stock's daily trading, costs and slippage, borrowing 1% to 15% a year, 13 versions, long and short or buys only.

| Long and short, a year | Before costs, to 2021 | After, to 2021 | Before, since 2022 | After, since 2022 |
|---|---|---|---|---|
| Every day, as listed now | +17.5% | -57% (wiped out) | +25.3% | |
| Every month, names kept | +8.4% | +1.7% | +25.0% | +18.6% |
| A 21st a day (best to 2021) | +15.4% | +2.4% | +57.1% | +39.9% |
| Every week, names kept, over $50M a day | +8.9% | +1.6% | +13.7% | +7.2% |
| S&P 500 fund | | +14.8% | | +10.4% |

- **Does the signal survive? Not by the rule set beforehand.** It is there before costs in both periods. After costs, no long-and-short version made more than 2.4% a year to 2021, with ranges that include a loss.
- **The good later years rest on one thing.** For the chosen version, shorts of stocks trading under $20M a day gave 27 of 40 points a year. The account pays 3% a year to borrow them; at 25% the chosen version lost 10% a year to 2021, at 50% it made 2% a year since 2022. We have no data on real borrowing costs or on whether the shares could be borrowed.
- Twice the costs: -8.9% and +19.0%. One day later: +0.9% and +38.5%. Random scores, every month with names kept: about -7% a year.
- **Buys only** made money after costs in both periods for most slower versions, but less than the S&P 500 fund.

## 4. Forward evaluation repaired
- Every row now has a status: waiting, held, finished, never entered, repeat, or unresolved (doubtful price, unproven ending, price record changed).
- The plan, costs, facts and wave answers of each candidate are frozen before the next open; every evening gets a line, also without leads, with fingerprints of the code, rules and prices, chained so that a later change shows. First results are kept when prices are corrected.
- A missing score is unknown, not average. An evening without a setup is an empty table, not an error.
- **Study and evening agree.** Six past evenings were played again with the nightly code: all 3,778 trades of the study came back, 3,775 with the same result; the other three differ by 1.1 points.
- The journal also judges which order of leads was best (our rank, each part, each part left out, four plain rules) once 50 trades are finished.
- The rows of December 30 and 31 were written before plans were frozen and are followed by the rule of their setup.

## 5. Leads and Labs
Each ranked opportunity now shows whether its setup made money, its stage, the six answers, similar cases with their range, tonight's conditions, and where simple rules would rank it. Setups that lost money in the past come last and say so; they are not hidden.

## Limits
- Costs, slippage and borrowing are assumptions.
- News is shown, not tested: no dated history for companies now gone.
- Today's sector labels are used for the past.
- Most holding times over 63 sessions have few separate periods.
- Forward results need time: the first open setups run 21 to 126 sessions.
- The matrix takes one condition at a time. Combining them would multiply the number of tries on years already seen.

## Deferred
Facts of about 1,440 companies now gone (about 14,400 calls); borrowing costs and availability; minute data; similar cases as a ranker inside setups; machine learning.

## Next hypothesis worth testing
**Overpriced, thinly traded stocks fall, and the gain belongs to those who can borrow them.** Three findings point there: falls give warning and rises do not, large falls start from weakness, and the Daily Book's later gains are shorts of thin stocks. The reason would be a real barrier, not a pattern: few can or dare to short them.
It should be tested in this order: (1) record each evening, for the Daily Book's shorts, whether they can be borrowed and at what cost; (2) fix the break-even cost beforehand; (3) judge only on evenings from then on. The buy side of the same idea needs no borrowing: leave such stocks out of every buy list and measure what that adds.

# Phase 7: managing trades (2027-01-01)

> **Corrected on 2027-01-02.** Dollars traded, company size and ratios to price were wrong before share splits. The studies were repeated; the numbers that count now are in the result files and there. See `docs/PHASE_9_1_REPORT.md`, section 1. The text below is as it was written.

Rules and 16 hypotheses: `docs/research/2027-01-01-phase-6-1-and-7-rules.md`, committed before the first result. Four changes made after a result are listed there.
Periods: 2017 to 2020 and 2021 to 2026, after costs and borrowing. Both had been looked at before, so **only the paper trades can confirm anything**. "±" and brackets are 95% ranges.

## The answer

- **No way of entering, stopping or selling beat the plan already in use** in both periods beyond luck, for any side and holding time. So the board keeps that plan.
- **One of 16 hypotheses holds**: compression points to larger moves than a stock's own swings explain. It says how far, not which way.
- **Buys over 42 and 63 sessions made money, but since 2021 less than the average stock.** Shorts lost with every plan in at least one period, mostly in both.
- **Nothing is validated.** Every new opportunity is now written down with its order before the open, and followed.

## 1. Corrections and their tests

`docs/PHASE_6_1_REPORT.md`.

## 2. What was asked and what is there

| Part | State |
|---|---|
| Entries: now, breakout, retest, pullback, base, delayed confirmation, limit price | Done, each with price, trigger, last day and reasons to withdraw |
| Readiness, eight states; change since the first evening | Done |
| Stops: usual, wide, technical, trailing, thesis, none (only to measure) | Done |
| Exits: time, target, half at a target, profit protection, fading momentum, lag, broken trend, tired wave, fading catalyst, thesis | Done |
| Price ranges and chances | Done. Shown as a forecast only where it was one |
| Sizes: equal dollars, equal risk, by swings, by portfolio risk | Done |
| Trade Management Lab (Strategies and lab, tab Trade management) | Done, with the plan in use next to every alternative |
| Board: state, first seen, reason for a change, order, sizes, ranges, paper trade | Done |
| Paper trades, nine shadow plans without money | Done; begins with the open of Jan 4, 2027 |
| Company guidance as a catalyst | **Not done**: no dated record of past guidance |
| Filters by category and by one of market, swings, trading, wave stage, sector | Done; two of the latter at once are not possible |

## 3. Architecture

One new folder, `src/barstore/trade`: names and numbers of plans (`rules`), prices (`world`), what becomes of a trade (`follow`), which stocks qualify (`qualify`), the account (`portfolio`), readiness, ranges, paper trades, study. The nightly board step is the same one, rewritten. Two new addresses, `/api/lab/trades` and `/api/lab/trades/groups`. No new data, package, menu item or order sent anywhere. The records are in the nightly backup.

2,706 tests pass, 2 are skipped. New ones cover the follower, limits, readiness, evening runs, late runs, changed prices and tampering with a record.

## 4. Hypotheses

Chance corrected for all 16.

| # | Idea | 2017 to 2020 | 2021 to 2026 | Holds |
|---|---|---|---|---|
| 1 | Buys: wide stop beats the usual one, 42 / 63 sessions | +0.55 / +0.60% | +0.35 / +0.45% | No |
| 2 | Buys: protecting a profit beats holding, 21 / 42 / 63 | -0.18 / -0.49 / -0.46% | -0.11 / -0.17 / -0.23% | No |
| 3 | Buys: waiting for a pullback beats buying now, 21 / 42 / 63 | -0.74 / -1.32 / -1.77% | -0.20 / -0.55 / -0.74% | No |
| 4 | Breakouts: confirmation beats entering now | -0.08% | +0.17% | No |
| 5 | Breakouts: waiting until volume calms | -0.16% | +0.25% | No |
| 6 | Momentum buys beat matched stocks, 63 | +1.23 [-0.65, +3.15] | +0.57 [-1.75, +2.92] | No |
| 7 | Momentum account beats its market exposure, a year | +10.5 [-9.2, +30.7] | +4.6 [-17.8, +28.4] | No |
| 8 | After a beat and a rise that holds, buys beat the average stock | -0.10% | -0.46% | No |
| 9 | After a miss and a fall that holds, shorts do | -0.06% | -0.19% | No |
| 10 | Waves: formation beats waiting for ignition, 21 / 42 | -0.20 / -0.18% | -0.39 / -0.37% | No |
| 11 | Waves: leaving when exhausted beats holding, 21 / 42 | -0.07 / -0.11% | +0.05 / +0.19% | No |
| 12 | **Compression points to larger moves** (rank correlation x 100) | 3.9 [3.0, 4.8] | 3.6 [2.9, 4.2] | **Yes**, chance 0.4% |
| 13 | Catalyst engine better soon after a report (x 100) | 0.8 | 0.5 | No |
| 14 | Strength turning better among strong stocks (x 100) | -0.5 | 1.1 | No |
| 15 | Sector leadership orders stocks over 63 (x 100) | 2.4 | -1.9 | No |
| 16 | Momentum sized by swings better for its risk | 0.00 | 0.00 | No |

**Withdrawn:** the first run of 7 and 16. The account held 63 names whatever it was told, so it was compared with itself. Repaired, tested, run again.

## 5. Plan in use against the alternatives

Made for each opportunity; nothing bought counts as zero.

| | Plan in use | Held, wide stop | Held, no stop |
|---|---|---|---|
| Buys 5 | +0.31, +0.01% | +0.61, +0.12% | +0.61, +0.16% |
| Buys 10 | +0.06, -0.18% | +0.20, -0.02% | +0.18, +0.07% |
| Buys 21 | +0.81, -0.10% | +1.21, +0.11% | +1.09, +0.23% |
| Buys 42 | +1.89, +0.11% | +3.05, +0.71% | +3.26, +0.94% |
| Buys 63 | +3.24, +0.44% | +4.76, +0.89% | +5.21, +1.30% |
| Shorts 5 | -0.65, -0.06% | -0.40, +0.16% | -0.27, +0.24% |
| Shorts 10 | -0.87, -0.60% | -0.97, -0.81% | -0.99, -0.77% |
| Shorts 21 | -1.60, -0.91% | -1.75, -1.22% | -2.07, -1.26% |
| Shorts 42 | -2.37, -1.76% | -2.86, -2.45% | -3.19, -2.38% |
| Shorts 63 | -2.46, -2.27% | -4.01, -3.08% | -5.04, -2.74% |

Choosing each year the plan that had done best until then did not help buys beyond luck. For shorts it lost 0.6 to 1.6 points less, mostly by opening fewer of them.

## 6. By trader and holding time

As an account of $200,000, 2% a stock, plan in use, a year:

| | Buys | S&P 500 at the same size | Shorts |
|---|---|---|---|
| Swing, 5 | +2.2, -0.2% | +2.0, +2.4% | -7.4, -1.4% |
| Swing, 10 | -1.0, -0.2% | +15.0, +11.4% | -32.9, -23.1% |
| Momentum, 21 | +6.3, +8.4% | +14.6, +13.3% | -32.1, -18.3% |
| Momentum, 42 | +9.6, +3.3% | +14.4, +13.2% | -27.5, -16.9% |
| Position, 63 | +14.2, +8.3% | +14.7, +13.2% | -29.6, -18.4% |

Buys and shorts together lost in both periods at every holding time. Categories that made money in both, with the plan in use: pullback 5, sector leader 42, emerging wave 63, momentum 63, all buys. Corrected for luck, none is proven.

## 7. Entries and exits

- **Waiting costs more than it saves for buys.** Over 42 sessions since 2021, waiting for a breakout filled 60% of opportunities and made +0.15% for each, against +0.71% at the next open. It missed 4,416 gains averaging 12.8% and avoided 7,118 losses averaging 14.1%, but paid more for what it bought.
- **For shorts** waiting lost less for each opportunity. For each trade the loss stayed about the same.
- **Breakouts:** since 2021 most waiting rules were better than entering at once by 0.1 to 0.6 points. Before, none clearly was. Not a rule yet, but the best candidate for the paper trades.
- **Exits:** selling when momentum fades, the stock lags or the trend breaks gave away much of the gain of buys held 42 and 63 sessions. Selling half at a target cost little and gained nothing.

## 8. Stops

Buys over 63 sessions, for each opportunity, and the average of the worst 5% of trades since 2021:

| Stop | 2017 to 2020 | 2021 to 2026 | Worst 5% |
|---|---|---|---|
| Usual (0.75 units) | +4.16% | +0.28% | -23.9% |
| Trailing | +4.04% | +0.50% | -33.5% |
| Technical level | +4.54% | +0.20% | -35.9% |
| Thesis | +1.76% | +0.24% | -28.4% |
| Wide (1.5 units) | +4.76% | +0.89% | -37.3% |
| None | +5.21% | +1.30% | -49.1% |

Tight stops make the worst trades smaller, not the average better. The price of that protection is not beyond luck either.

## 9. Size

Buys over 63 sessions, a year and worst fall:

| Size | 2017 to 2020 | 2021 to 2026 |
|---|---|---|
| Equal dollars | +14.2%, -36% | +8.3%, -41% |
| Equal risk | +16.7%, -30% | +8.9%, -37% |
| By swings | +12.8%, -33% | +7.0%, -33% |
| By portfolio risk | +4.6%, -32% | +3.2%, -36% |

Equal risk was a little better here, but not over 21 and 42 sessions. No size turns a losing list into a winning one. The paper account stays with equal dollars.

## 10. Waves

- Buying when a wave forms made less than waiting for ignition at 21 and 42 sessions.
- Buying at formation and holding to the end still made money in both periods: +1.4% and +0.2% over 21 sessions, +3.3% and +0.5% over 42, +4.5% and +0.5% over 63. Short waves lost at every stage in at least one period.
- About 40% of waves never developed, whatever the stage.
- Buys in later stages made much in 2017 to 2020 and lost since 2021 at 63 sessions. Early or late is not the answer by itself.

## 11. Momentum and catalysts

- Momentum, 50 names, 63 sessions: +24.5% and +16.9% a year, against +15.7% and +13.6% for the S&P 500, with a fall of 44% against 24.5% since 2021. What the market does not explain is not beyond luck.
- 100 names at random made +11.0% and +7.0%, so choosing strong stocks did add something. 20 names were worse than 50.
- After earnings: 57,669 reports. No condition, for buys or shorts, at any holding time, beat the average stock in both periods.

## 12. From the board of Dec 31, for the open of Jan 4

203 stocks qualify as buys and 173 as shorts. First seen that evening, with their paper orders:

| Side | Stock | Kind, sessions | Class | Entry | Close | Wrong at | Target | Shares |
|---|---|---|---|---|---|---|---|---|
| Buy | WEN | Momentum, 63 | Paper-trading | Ready | 10.20 | 8.16 | 14.48 | 392 |
| Buy | CHWY | Pullback, 5 | Paper-trading | Ready | 25.51 | 23.89 | 28.74 | 156 |
| Buy | AKAM | Emerging wave, 63 | Paper-trading | Still forming | 122.62 | 98.26 | 171.33 | 32 |
| Buy | RBRK | Strength turning, 21 | Research | Ready | 167.97 | 141.14 | 221.64 | 23 |
| Short | CAMT | Strength turning, 21 | Research | Ready | 75.50 | 85.22 | 56.06 | 52 |
| Short | KRG | Compression, 10 | Research | Ready | 23.83 | 24.44 | 22.62 | 167 |
| Short | VCTR | Trend, 42 | Research | Ready | 101.64 | 111.38 | 82.17 | 39 |
| Short | HUT | Emerging wave, 63 | Research | Close to its breakout | 51.89 | 62.27 | 13.08 | 77 |

None of these is a validated trade.

## 13. Paper trades

111 buys and 104 shorts are written down for the first open, each also with nine shadow plans that use no money. Opportunities already alive before are marked as worked out afterwards and get no order. Every line is kept as written and chained, so a later change is seen. A strategy shows a result from 20 finished evenings: early February at the soonest for five-session trades, later for the others.

## 14. Limits

- All past years had been looked at before.
- Daily prices do not say whether the stop or the target came first; the stop is assumed.
- **Chances:** a price goal could be forecast in only 6 of 80 cases, and only slightly better than the average share. All others are labelled as past shares.
- **Readiness and change after five sessions did not separate good from bad.** Opportunities called "weakening" did as well as "strengthening" ones. They describe; they do not predict.
- Borrowing costs of the past are estimates.
- Sector names come from two lists, so some sectors appear twice in the lab.
- On a phone the side menu leaves little room for the page, as before.

## 15. Next

1. Judge the breakout entries (delayed confirmation, pullback) on the paper trades, as written now.
2. Use compression for the size of a move: target distance and holding time, fixed before testing.
3. Keep report schedules and test "wait for the report" when there are enough.
4. Find what makes shorts work at all before more ways to manage them: only in falling markets, or only against a matching buy.
5. Backlog: one list of sector names; a page layout for phones; a dated record of company guidance.

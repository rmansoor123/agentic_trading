# Phase 4: rules and hypotheses, written before any Phase 4 result

Committed before the first run. Changes after a result are listed at the end, with the reason.

## What counts as evidence
- **Learning years 2014 to 2020, check years 2021 to 2026** (Daily Book: 2014 to 2021 and 2022 to 2026, the split its signals were chosen with). Every one of these years has been looked at in earlier phases. The check is therefore a consistency check, **not independent evidence**. Only the forward journal, from 2026-12-30 on, is independent.
- 2003 to 2013 stays closed. Opening it needs one frozen rule and is not part of this phase.
- Net profit (after costs) and the lead over the average stock are always two numbers. Labels, from a 95% range by blocks of months: **negative** (whole range of net under 0), **positive** (whole range above 0 after correction for the number tried, in both periods), otherwise **inconclusive**.
- A label belongs to one rule as written. It is never given to a family of ideas.
- Everything tried is counted in `docs/research/experiments.jsonl`.

## A. Waves
**Large move**, for horizon h (5, 10, 21, 42, 63, 126, 252), from the next open. Both must hold within h sessions, on the same side:
absolute, the price moves at least 10, 15, 20, 25, 30, 40, 60%; and relative, the move beyond the market's part (beta of the year before) is at least 2 of the stock's own usual swings times the square root of h.

**Six questions, one answer each, never mixed.** Linear weights on places of the day (the Phase 2 method and its one brake, not tuned), learned on the learning years, every fifth session:
| Question | Answer learned | Simple rival |
|---|---|---|
| Potential | a large move on either side | usual swings alone |
| Direction | up, among those with a large move on one side only | six-month return |
| Magnitude | largest move beyond the market, in own swings | usual swings |
| Duration | session of the largest move divided by h | usual swings |
| Entry timing | the price first goes half a swing of the first fifth of h against the lead's side | five-day return |
| Downside | worst price on the way, in percent | usual swings |
Shown as useful only where it beats the rival in the check years with a range that leaves out zero. 252 sessions is reported as early: few separate periods.

**Detection.** With hindsight, every wave of 21, 63 and 126 sessions is marked: start is the lowest close, peak the highest within h (mirrored for falls), large by the definition above, waves of one stock do not overlap. Then for the stages formation, ignition, expansion, maturity: found or missed before the peak, sessions after the start, share of the move still ahead at the next open, worst price before the peak; and for every signal, whether a large move followed (false positives otherwise). Rivals: the first close at a 20-session high; a random day.

**Winners against others.** Same day, same fifth of swings, same third of dollar volume: stocks that made a large rise, a large fall, and neither; and formations that failed. Difference of places, learning and check years.

**Stages.** From the first session of each stage, all horizons: net, lead over the average stock, share with a large move each way. Acceleration is the first session on which a wave in expansion gains more over F than over the F before; resumption is the first session of expansion after a decay; exhaustion is maturity.

**Analogues.** 17 facts fixed here: m_spy_200, m_vol, m_above50, s_63, i_63, r_5, r_21, r_126, hi_252, d_50, vol_21, v_trend, e_age, tight, adx, size of the short and of the medium wave. The 200 nearest rows of the learning years, at most one a stock and month. Question: does the average result of the 200 put the check years in the right order, and do their ranges hold the result as often as they should?

**Catalysts** at ignition and expansion: a report within five sessions that beat (missed) and moved the stock the same way; another report within five sessions; none within 21; short interest of 15% or more; a gap of the kind already in the database.

## B. Hypotheses about strategies, tested once each, corrected for ten
Each says why somebody would pay us.
1. Breakouts within five sessions of a beat that lifted the stock do better than other breakouts (investors react slowly to reports). Buy; mirror for shorts after a miss.
2. Failed breakouts pay more when swings of the market are high (top third): those who must trade pay for liquidity.
3. Trend continuing pays more in a bullish market for buys, in a bearish one for shorts (money follows results).
4. Trend continuing pays more in strengthening industries, mirrored in weakening ones (news spreads slowly within an industry).
5. Trend continuing pays more among calm stocks (lowest third of swings): gamblers overpay for jumpy ones.
6. Setups pay more in stocks that trade under $50M a day, before costs, and lose that lead after costs (limits to arbitrage).
7. Shorts with 15% or more already sold short do worse (squeezes).
8. Buying a formation of a rise pays more within 5% of the one-year high (holders under water are absent).
9. Trades named by two strategies of different kinds pay more than those named by one.
10. Shorts of expensive, unprofitable companies (margin under 0, top third of swings) pay more in a weak market.

**The matrix.** 40 rule sides and 48 setups, each by market state (4), sector state (5), dollars a day (3), swings (3), report (3: within 5 sessions, over 55 sessions ago so the next is near, neither), company size (3), six-month return (3). A cell is *found* when in the learning years it makes money after costs and leads with a chance of luck under 5%; *confirmed* when it does both again in the check years after Holm for the number found. The same is done with conditions shuffled within months: that says how many would be found by luck.

**Together.** Rankers within the evening's setups: chance, six-month return, calm, five-day reversal, dollars traded, the Phase 3 rank, each wave answer, analogues, number of agreeing strategies, and the plain average of all. Best fifth of a month against the rest. Each part's own contribution: the average without it.

**Made exact on 2027-01-01, before part B was run.** "Trades" are the setups of Phase 3 with the exit their plan uses; the four holding times count equally. A hypothesis compares the trades inside its condition with the other trades of the same setup, side, holding time and month, after costs (hypothesis 6 also before costs). Buys and shorts are pooled, each measured on its own side. It is supported when the difference is above zero with a chance of luck under 5%, corrected for ten, in the learning **and** in the check years, and whether the trades inside then also make money is reported next to it. The answers and analogues are learned on 2014 to 2020, so as rankers they are judged on 2021 to 2026 only. Funds and stocks outside the database have no conditions and are left out of the matrix.

## C. Daily Book as an account
Signals, orientation and sector-neutral construction stay as chosen in December 2026 (`v2_industry:sector_neutral`, 100 and 100 names). Nothing about the signal is fitted here.
- **Account:** $200,000, whole shares, decided at the close, filled at the next open; no order over 1% of usual daily dollars; gross value with the hedge at most twice the equity; no interest on cash.
- **Costs each way:** half spread and slippage by dollars traded as in the engine (0.07%, 0.12%, 0.22%) plus 0.1 x daily swing x square root of the order's share of a day's dollars. Borrowing a year: 1%; 3% under $20M a day; 5% from 15% of shares sold short; 15% from 30%.
- **Versions (13):** everything renewed every 1, 5, 10, 21 sessions; the same four, but a name stays while it is in the best 30% of its sector; a fifth, a tenth or a 21st of the book renewed each day; weekly with retention on a score averaged over time (half-life five sessions); weekly with retention, names of $50M a day or more only. Each as long and short with hedge, and as buys only.
- **Choice:** the best net Sharpe ratio of 2014 to 2021, long and short. The years after only confirm or not.
- **Survives** means: net return above zero in both periods, the range of the daily net result leaves out zero in both, and still above zero at twice the costs and with entry one day later.
- **Rivals:** S&P 500, the average stock, and the same account with random scores (what trading alone costs).

## Changes after a result
1. **Pairs of strategies (B, Together).** The first run called 161 pairs complementary. It counted two strategies as agreeing when both named the stock in the same week, also when the second did so *after* the entry of the first. That is look-ahead, and the numbers were thrown away. Now the other strategy must have named the stock the same evening or in the four sessions before, and both periods must stand after Holm for all pairs.
2. **Daily Book account (C).** The first two runs gave empty accounts (stocks without a price or without known trading turned totals into unknowns). Repaired and covered by tests before any result was seen; no rule changed.
3. **Strategies in the matrix (B).** The first run left out the 16 rule sides that trade at month end. They were added before any cell was read.
4. **Analogues as a ranker inside the setups (B, Together)** were not run: finding the nearest cases for every past setup takes most of an hour of computing, and part A had already shown that they do not order returns (0.50 to 0.52). They are judged on their own sample there.
5. **Added after the result, as description only:** the anatomy of the Daily Book account (by year, side, kind of short, without its best names) and what it makes when thinly traded stocks cost 10%, 25% or 50% a year to borrow. Neither is used to choose anything.

# Phase 4.1 and Phase 5: rules, gate and hypotheses, written before any result

Request: `2027-01-01-user-phase-4-1-and-5.md`. Changes after a result are listed at the end, with the reason. Everything tried is counted in `experiments.jsonl`.
All years from 2014 to 2026 have been looked at in earlier phases. **Nothing on them is independent validation**; they can contradict a finding, not prove it. Only what is frozen from now on and judged later can. 2003 to 2013 stays closed.

## Phase 4.1: what is wrong and what it becomes
| # | Defect found in the code | Repair |
|---|---|---|
| 1 | `matrix.label` asks for `held`, which only conditional cells can get: a whole strategy can never be called positive. One label mixes money, lead and luck | Four separate gradings: **money** (net), **lead** (against the average stock), **risk** (net result against its own spread), **confidence** (chance of luck, corrected for the family). Whole strategies are their own family of 88. Trades that end after 2020 leave the learning years |
| 2 | Limits are checked at the close of the decision. After a gap, fills can leave buys-only cash below zero or gross value over twice the equity. Partial fills are not whole shares | At the open: sales and covers first; then purchases and new shorts, cut so that cash (buys only) or gross value (long and short) holds **at the fill prices and after costs**; whole shares; what was cut waits. Equity under 30% of gross value at a close is a margin call: cut back at the next open |
| 3 | The account knows a stock's last session before the market did (`last`), and a day's move beyond halving or doubling is cut off even when it was real | The account sees only prices up to the day. Moves are cut only on days marked doubtful by `doubts.parquet` |
| 4 | A stock that stops trading is settled the next day at its last price; an unproven ending too | Capital stays tied until the stock trades again or, for an ending proven by `endings.parquet`, ten sessions after its last price. An unproven ending is never settled: it stays in the gross value and is reported; also shown with those longs worth nothing |
| 5 | The journal freezes `full` with the first result, so a trade stopped out early never becomes countable | The result stays frozen; maturity is worked out again every evening from the calendar alone |
| 6 | Wave labels call a window with missing or doubtful prices "no large move"; detection never asked | Three values: yes, no, unknown. Yes and no only when the whole window is known. A proven ending is known. Counts of unknown are reported |
| 7 | Rankings compare with the whole month, also later days, and only with setups that filled | Ranked within the evening, among everybody with a setup that evening: filled, unfilled, repeats and unresolved. A pick that never filled is a pick without a trade |
| 8 | Studies charge 1% borrowing for every short, the account charges by kind of stock | One place for costs (`lab/execution.py`) for studies, journal and account. Borrowing has a usual and a hard case and a word for what we know: `easy`, `unknown`, `hard`. We have no lender's data |
| 9 | No control shows that the engine can find an edge | Made-up markets with a built-in good rule, a built-in bad rule and random rules, through the same code |
| 10 | | Everything affected is run again; before and after side by side |

Borrowing a year. Usual: 1%; 3% under $20M a day; 5% from 15% of shares sold short; 15% from 30%. Hard case: easy 1%, unknown 10%, hard 50%. Easy: $200M a day or more and under 10% sold short. Hard: 30% or more sold short.
Order size in studies: $10,000, for the market impact.

### Gate: Phase 5 starts only if all hold. None asks for a profit
- G1 For each repair a test that fails on the old code and passes now.
- G2 On the real data, all versions of the account: cash of buys-only never under zero, gross value after fills never over twice the equity, whole shares only.
- G3 Cutting the data off on a day changes nothing before that day (account, labels).
- G4 Made-up markets: the good rule is graded positive, the bad one negative, and of 100 random rules at most 5 are positive or negative in money and lead after correction.
- G5 Six past evenings played again agree with the study: at least 99% of trades with the same result.
- G6 All tests pass.

## Phase 5, part B: predicting returns
**Stock-days:** the database, stocks over $5 and $20M a day. Results from the next open. Horizons 5, 10, 21, 42, 63.
**Factors,** three for each family, sign fixed now, as places of the day:
| Family | Factors (higher = expected to do better) | Why it should pay | Main horizon |
|---|---|---|---|
| Momentum | one year without the last month; 126 days; closeness to the one-year high | news is digested slowly | 63 |
| Residual momentum | the same year, and half year, without the last month, after the market's and the industry's part, in own swings; 63 days against its industry | as above, without the bets on market and industry that make momentum crash | 63 |
| Reversal | minus 5 days; minus 5 days after market and industry; minus 21 days | those who must trade pay those who wait | 5 |
| Earnings drift | move on the last report; beat or miss; both where they agree; only within 60 sessions, else neutral | investors underreact to reports | 42 |
| Sector leadership | sector over 63 days; industry over 21; industry over 126 | money moves through groups slowly | 21 |

**Scores.** Each factor; each family (plain average of its three places); `equal` (plain average of the five families); `ridge` (regularized linear on the 15 factors plus daily swings, dollars traded, company size, shares sold short; brake 0.02, as before, not tuned); `logit` (the same inputs, regularized logistic). Absolute return and direction also get four market facts.
**Five answers, never mixed:** return; return against the average stock; rose or not; large move either way (Phase 4 definition); worst price on the way.
**Validation.** Year by year from 2017: learned on all earlier years, every fifth session, without rows whose result reaches into the year. Read as 2017 to 2020 and 2021 to 2026. Ranges from blocks of months.
**Measured:** rank correlation (main measure) and plain correlation with the later return; share of the 10, 20, 50 best of the day that led; calibration in tenths; result a trade after costs for both sides; turnover; decay when entered 1, 2, 5 sessions later; costs at 0, 1, 2 times, hard borrowing. By market state, sector, liquidity, swings, catalyst, persona (swing 5 and 10, momentum 21 and 42, position 63).
**Redundancy:** correlation of factors; what each adds to the others (its rank correlation after the other families are taken out); the combination without each family.
**A more complex model** is tried once (the ridge with products of pairs of families) only if `ridge` beats `equal` in rank correlation by 0.005 with a range above zero on at least two horizons. Otherwise it is not built.
**Supported** means, in both periods: rank correlation above zero with its range, *and* the best 20 a day make money after costs with their range. Less than that is "information, not money" or "nothing".

**Hypotheses,** corrected together for eight. 1 to 5: each family's rank correlation with the return against the average stock at its main horizon is above zero in both periods. 6: `ridge` beats `equal` at 21 sessions. 7: the wave ranker finds more right ones among its 20 than the best of momentum, breakout and relative strength, on both sides, at 21 sessions. 8: the best 20 and worst 20 of `ridge` at 21 sessions together make money after costs.

**Accounts.** $200,000, the repaired simulator, 50 names a side without sector limits, a part of 1/h renewed each day; long and short with hedge, and buys only. For each family at its main horizon, `equal` and `ridge` at 5, 21 and 63. Net, before costs, one day later, hard borrowing, random scores.

## Part C: early waves
Horizons 21 and 63, both sides. Right: a large move that way (Phase 4 definition, repaired labels).
1. **Discovery:** formation or ignition of the short or medium wave on that side, or a new 20-day closing extreme, within the last five sessions.
2. **Qualification:** the wave has travelled less than two of its units, and the stock is in the upper 40% for potential.
3. **Ranking:** logistic chance of a large move that way minus the chance of one the other way, learned year by year as above, on the Phase 4 facts.
4. **Entry readiness:** within one and a half usual 5-day swings of its 20-day average.

Each step is judged by precision, recall, and the share of movers that went the right way, for lists of 5, 10, 20, 50, 100 a day. Rivals on the same days: 126-day return, closeness to the one-year high (low), 63 days against the industry, daily swings alone, chance. Also: sessions after the start of the wave, share of the move still ahead, waves never listed, worst price before the peak, and whether +20% (+30% at 63) came before -10%, mirrored for shorts. Genuine waves are laid next to failed formations and to stocks with the same swings and trading that made no wave.

## Part D: forward
Every evening, before the next open, frozen with fingerprints: all scores of all stocks, and for each score, horizon (5, 21, 63) and side the 20 names it would take. Each is its own cohort with its persona. Judged against chance, the three plain rules, and everybody. An account for each. **The system abstains:** a model list is called a lead only when its score is supported as defined above; otherwise it is shown as under observation.

## Changes after a result
1. **G2, made exact** while the repaired account was tested on made-up prices, before any real result: a gap against the account can carry *old* positions over twice the equity without an order. What must hold is that no order that adds risk is filled while it would leave the gross value over the limit.
2. **Repair 3, after the first run of the accounts.** Without the old cut, several versions were wiped out on one day. The cause was not the market: 1,732 doublings in a day since 2022 among stocks once in the book, most of them broken records of stocks that trade almost nothing (a price of $0.0028, the next day $127). `doubts.parquet` only looks at stocks over $20M a day. A move beyond halving or doubling now counts only if the trading confirms it (a price the session before, at least three times the usual dollars, and no more than ten times the price). Otherwise that day counts as no move. Real crashes and squeezes stay in, which the old cut took out.
3. **Look-ahead check (G3), after its first run.** Two things. The check itself had taken out later splits, which are needed to bring the vendor's old dividends back into the units of their day; they stay in now, later dividends go. And one of 590,086 wave labels hung on the last digit of a price that fell exactly 20%: a move of exactly the size now counts (tolerance 0.000001), and all labels were made again.
4. **Accounts of part B, after their first run.** They were to hold about 50 names a side. They held about three, at times one, because a slow score puts the same stock first every day and each daily part bought it again; earnings drift showed +100% a year for 2017 to 2020 that way. A part now takes the best names no other part holds (42 to 63 names, by holding time). This takes the best-looking result of the first run away.

# Phase 6: four engines and the opportunity board (2027-01-01)

> **Corrected on 2027-01-02.** Dollars traded, company size and ratios to price were wrong before share splits. The studies were repeated; the numbers that count now are in the result files and there. See `docs/PHASE_9_1_REPORT.md`, section 1. The text below is as it was written.

Rules, hypotheses and classes: `docs/research/2027-01-01-phase-5-1-and-6-rules.md`, committed before the first result. Changes made after a result are listed there.
Periods: 2017 to 2020 and 2021 to 2026, after costs. Both had been looked at before, so **nothing here is an untouched check**. Only the forward test can confirm an idea.

## The answer

- **The board works every evening**: buys and shorts, each with its reasons, what speaks against it, a plan, its past cases and a class.
- **Nothing on it is validated.** 0 of 12 hypotheses hold.
- Engines that agree did no better than engines that do not. "4 of 4 engines" is a description, not a better chance.
- **Catalyst repricing** is the one engine that adds to the others in both periods. It is far too weak to trade alone.
- Every short category lost money in both periods with its plan, and none made money in both when simply held. Nine of 13 buy categories made money in both, but since 2021 all 13 made less than the average stock: the market rose, the choice did not help.

## 1. Features completed

- Four engines (`src/barstore/alpha/engines.py`): Strength turning, Compression and expansion, Catalyst repricing, Sector and leadership. Each gives a direction, a separate place for the size of the move, how much it knows, and how long it has said so.
- Combination (`fusion.py`): for and against, conflicts, plain average, learned weights, leaving one out. Places among the day's stocks, never shown as a chance.
- Waves: three types, seven states, five holding times, lists of 5 to 100.
- Board (`board.py`, All ideas, tab Board): 11 categories, three traders (swing, momentum, position), five classes.
- Plan for each lead (`plans.py`): price range for the entry, stop, target, last day, gain to risk after costs, borrowing.
- Learning (`lessons.py`): every lead followed, why it ended as it did, every large move and whether the board had it. No model is retrained or promoted by itself.
- Research page: Strategies and lab, tab Engines and board.

## 2. Defects found while building

- The plan sold a stock halted on its last day at its last price. It is now sold at the next open, as everywhere else. This changed 6 to 41 of 3.9 million plans at each holding time. The studies were run again.
- The eight faults of Phase 5.1: `docs/PHASE_5_1_REPORT.md`.

## 3. Architecture

One new folder, `src/barstore/alpha`, one nightly step after the predictions (`scripts/precompute_board.py`), two addresses (`/api/board`, `/api/lab/engines`). It reads the tables of Phases 4 and 5. No new data, no new package, no order is sent anywhere.

## 4. Tests

2,619 tests pass, 2 are skipped. 
New here: engines and plans know nothing of the future, the plan follower equals the trade engine on random trades, a stock is on one side only, endings are written once, a doubtful price gives no result, a late run writes nothing.

## 5 and 6. Order of stocks, next to simple rules

Rank correlation times 100: 0 is no knowledge, 3 is good for stocks. Bold: the range is above zero.

| 21 sessions | 2017 to 2020 | 2021 to 2026 | Best 20 buys against the average stock, a trade |
|---|---|---|---|
| Strength turning | -0.6 | +0.4 | -0.10%, -0.36% |
| Compression and expansion | -0.6 | -0.3 | -0.27%, -0.34% |
| Catalyst repricing | +0.9 | +1.2 | +0.42%, -0.58% |
| Sector and leadership | -2.0 | -1.1 | -0.06%, -0.88% |
| Plain average of the four | -0.9 | +0.1 | -0.30%, +0.02% |
| Learned from the four | +1.6 | **+1.5** | +0.42%, +0.19% |
| 15 factors, plain average | +1.5 | +0.3 | +0.91%, -0.50% |
| 15 factors, learned | +0.5 | +1.3 | -0.54%, -0.25% |
| Earnings drift | +1.3 | **+1.1** | +1.35%, -0.53% |

The learned combination did not beat the plain average with a range above zero in both periods at any holding time, so by the rule **the board uses the plain average**.

## 7. By engine

| Engine | What it is worth |
|---|---|
| Strength turning | Nothing dependable at any holding time |
| Compression and expansion | Nothing for direction, a little for size: a large move, either way, is slightly more likely |
| Catalyst repricing | Right direction in both periods at all five holding times, ranges mostly touching zero. Removing it makes the average worse in both periods at 5 and 21 sessions |
| Sector and leadership | Wrong way at 5 to 21 sessions: recent leaders fell back. It does point to larger moves |

A stock's own daily swings know far more about a coming large move (+8) than any engine (at most +3).

## 8. Combinations

Buys held 21 sessions, against the average stock: one engine for and one against -0.24% and -0.34%; three for and none against -0.39% and -0.30%; all four for -0.39% and -0.12%. Shorts: the same picture, lower. Of 132 pairs and ages of signals, none beat the average stock in both periods. Engines added to the 15 learned factors: no gain.

## 9. By market and holding time

- Market, sector, size, swings, trading volume, time since a report: no group in which the best 20, on either side, beat the average stock in both periods with a range above zero.
- The five-day logistic model orders stocks better among those trading under $50M a day (+1.9, +2.6) and among jumpy ones (+2.3, +2.6). Earnings drift does in rising markets (+1.6, +1.2). Six of 231 groups at the holding times fixed in advance: about what luck alone can give.
- Momentum buys in a bullish market over 63 sessions: +2.3% and +0.5% against the average stock, both ranges include zero.
- **Board categories**, a trade after costs:

| Buys | Sessions | With the plan | Held to the end | Against the average stock |
|---|---|---|---|---|
| Emerging wave | 63 | +4.19%, +0.19% | +6.93%, +0.44% | +3.33%, -1.29% |
| High-quality momentum | 63 | +3.04%, +0.44% | +5.29%, +1.38% | +1.30%, -0.56% |
| Sector leader | 42 | +1.99%, +0.17% | +3.29%, +0.68% | +0.36%, -0.63% |
| Trend continuing | 42 | +1.44%, -0.16% | +3.22%, +0.76% | -0.13%, -0.33% |
| Strength turning | 21 | +0.52%, 0.00% | +0.80%, +0.35% | -0.47%, -0.35% |
| Catalyst | 10 | +0.14%, -0.10% | +0.18%, +0.14% | -0.29%, -0.12% |
| Pullback in a trend | 5 | +0.49%, +0.07% | +0.81%, +0.21% | +0.50%, -0.09% |
| Breakout | 10 | -0.10%, -0.21% | +0.01%, -0.04% | -0.37%, -0.31% |

Stops cost money on most buys: 44% of 63-session plans were stopped and 21% reached the target.

## 10. Waves

- The early-wave list of 20 finds more large moves than chance: upwards within 21 sessions 3.4% and 4.2% of names, against 2.2% and 2.5%; downwards 5.9% and 4.9%, against 3.1% and 2.3%.
- It still makes no dependable money: nearly as many of its names make the large move the other way.
- Adding the engines makes the 21-session list less precise (-0.6 points for buys in both periods) and helps at no other holding time.
- False breakouts looked **stronger** on the day than real ones: more volume, higher engine places. Waves that went the wrong way looked like those that worked. We have no fact yet that tells them apart.
- No state of a wave beat the average stock in both periods with a range above zero.

## 11. Real examples, evening of Dec 31, 2026, for the open of Jan 4

| Stock | Side | Category | Class | Entry range | Wrong at | Target | Why it is not higher |
|---|---|---|---|---|---|---|---|
| SentinelOne (S) | Buy, 10 sessions | Catalyst: +20% on its report 18 sessions ago, 4 of 4 engines | Paper | $38.48 to $41.72 | $35.45 | $46.98 | Past gains could be luck |
| MP Materials (MP) | Buy, 63 sessions | Emerging wave, 3 of 4 engines; three strategies name it as a short | Paper | $41.37 to $44.44 | $33.71 | $60.43 | The same |
| Lennar (LEN) | Short, 10 sessions | Catalyst: missed the estimate 9 sessions ago, 3 of 4 engines, easy to borrow | Research | $58.09 to $61.36 | $64.41 | $52.81 | Past cases like it lost money |
| Camtek (CAMT) | Short, 21 sessions | Strength turning, 3 of 4 engines; borrowing not known | Research | $71.26 to $76.91 | $85.22 | $56.06 | Past cases like it lost money |

These are for paper, not advice to trade.

## 12. Forward test

Starts with the evening of Dec 31: 2,186 leads and their plans, written before the open of Jan 4. Results are shown from 20 finished evenings: early February for 5 sessions, early May for 63. They are kept apart from everything worked out from the past.

## 13. Limits

- The past periods were used before. A rising market helped every buy.
- Dead companies' reports are missing, which flatters Catalyst repricing.
- Daily prices: when stop and target fall on one day, the stop counts first.
- Shorts use estimated borrowing costs. Ask the broker.
- The same stock can fit several categories, so cases are not independent. Ranges are made by groups of days to allow for that.

## 14. Next hypotheses, to be fixed before testing

1. **Momentum over 63 sessions, buys only, hedged with the index**: it is the only account ahead in both periods. Does what is left after the market pay?
2. **Catalyst repricing with the text of the report**: does a raised forecast tell lasting moves from short ones?
3. **False breakouts**: since the real ones looked calmer, does waiting one to three sessions for volume to fall help?
4. **Wider stops or none** on buys of 42 and 63 sessions.
5. **Shorts only** where borrowing is easy and the whole market is falling, fewer and later.

## 15. Backlog

Ten engines are described with what they need (`src/barstore/alpha/backlog.py`, shown on the research page): accumulation, change points, fundamental acceleration, exhaustion, supply and demand, institutions, options flow, macro, market stress, similar past days. Options need about six months of our own records. Reports of dead companies need about 14,400 data calls, which wait for approval.

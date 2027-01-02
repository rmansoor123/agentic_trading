# Phase 8: market states, strategy fit and waves (2027-01-01)

> **Corrected on 2027-01-02.** Dollars traded, company size and ratios to price were wrong before share splits. The studies were repeated; the numbers that count now are in the result files and there. See `docs/PHASE_9_1_REPORT.md`, section 1. The text below is as it was written.

Request: `docs/research/2027-01-01-user-phase-7-1-and-8.md`. Rules and 16 hypotheses: `docs/research/2027-01-01-phase-7-1-and-8-rules.md`, committed before the first result.
Corrections to Phase 7: `docs/PHASE_7_1_REPORT.md`.
Periods: 2017 to 2020 and 2021 to 2026, after costs and borrowing; learned waves start in 2018, because company facts start in 2017. Both periods had been looked at before, so **only the paper trades can confirm anything**.

## The answer

- **None of the 16 hypotheses holds.** Choosing strategies by market, group or stock state did not make them better beyond luck.
- **So states are shown on the board but do not change any rank.** They may do so only once a hypothesis holds and makes money.
- **Nothing is validated.** The best class on the board is "paper": past cases made money in both periods, but luck is not ruled out.
- **Waves: the size of a move can be forecast, its direction hardly.** The learned list is right more often than before, but does not earn more.
- **Shorts still lose** in every state tested, so they stay a research track with their own paper account.

## 1. What was asked and what is there

| Part | State |
|---|---|
| 7.1 Corrections | Done, with before and after |
| Market, group and stock states; early turns | Done: eight market states, seven group states, five stock forms, each with "unclear", five kinds of turn |
| Strategy fit | Done for 24 strategies in every state. Nothing usable, so nothing switches by itself |
| Waves: learned chances, ranking, missed waves, invalidation | Done |
| Four tracks: momentum, early turns, breakouts, waves | Done |
| Board: Ready, Approaching, Forming, Deteriorating; rank and reason | Done. Few or none is allowed |
| Lab: tab "Regimes and strategy fit" | Done |
| Turns of the whole market | **Described only**: too few cases for a verdict |

No new data, package, menu item or order sent anywhere.

## 2. Architecture

- `src/barstore/regime`: states of the market, groups and stocks; `suit` holds past results in each state; `tonight` reads the evening. The same code serves past and evening; on Dec 28 and Nov 16, 2026 both gave the same market state and 99.95% to 100% of the same stock forms.
- `src/barstore/alpha/rank.py`: rank among candidates of the same side, strategy and holding time: first evidence, then readiness, then the engines' average.
- `src/barstore/trade/ledger.py` and `promote.py`: account book and the checks before "validated".
- Scripts: `run_phase8_ideas.py`, `run_phase8.py`, `ship_phase8.py`. The last one keeps nothing unless two runs agree in every byte.

## 3. Experiments

Chance corrected for all 16. Differences are for each opportunity after costs, unless stated.

| # | Idea | 2017 to 2020 | 2021 to 2026 | Holds |
|---|---|---|---|---|
| 1 | Stocks turning from weak to strong beat stocks like them, 42 sessions | -0.70% | -0.58% | No, wrong way |
| 2 | Strongest stocks of a group that turns up beat the average stock, 42 | +0.04% | -0.65% | No |
| 3 | Momentum 63: bullish market better | -2.89% | -0.28% | No |
| 4 | Pullback 5: leading group better | +0.08% | +0.09% | No |
| 5 | Breakout 10: quiet before and strong better | -0.09% | -0.13% | No |
| 6 | Emerging wave 21 / 63: accelerating in a rising group better | +0.03 / +0.17% | +0.10 / -0.32% | No |
| 7 | Pullback 5: sideways or unclear market better | too few | -0.51% | No |
| 8 | Reversal 10: already ahead and above its average better | +0.77% | -0.24% | No |
| 9 | Catalyst 10: surprise, move and group agree better | -0.31% | +0.26% | No |
| 10 | Shorts 21 / 42 / 63: bearish market or weak group better | -0.24 / +0.96 / -0.63% | -0.17 / +0.27 / -0.43% | No |
| 11 | Waves 42: learned list right more often, points | +6.8 [-2.1, +14.8] | +5.4 [+0.6, +10.0] | No |
| 12 | Waves 42: learned list makes more | -1.74% | +0.28% | No |
| 13 | Residual momentum beats what market, size, strength and swings explain, a day | +0.01% | +0.01% | No |
| 14 | Momentum divided by swings better for its risk, a day | -0.02% | +0.01% | No |
| 15 | Strong and quiet beats strong and not quiet, 21 | +0.06% | +0.10% | No |
| 16 | Choosing market states by what they paid before | -0.02% | +0.07% | No |

**Could the test find something real?** Yes: planted gains and losses were found in all six tries, and none of 180 shuffled versions held. Differences smaller than the ranges, often one to several points, cannot be seen with this much history.

**Looked at afterwards, proving nothing:** in 21 combinations a buying strategy lost money in both periods, for example breakouts in a strong bullish market. The board names them as a warning. Nine combinations did better in both periods, for example emerging waves over 63 sessions in a sideways market, +4.1% and +5.1%. Among so many combinations some look good by chance.

## 4. The four tracks

**Momentum.** A year after costs, and the largest fall:

| Account | 2017 to 2020 | 2021 to 2026 | Largest fall |
|---|---|---|---|
| As it is | 24.5% | 16.9% | -32 / -44% |
| Bought only in a bullish market | 11.7% | 15.7% | -35 / -37% |
| Only groups that are not weak | 22.5% | 15.0% | -33 / -46% |
| Both conditions | 9.7% | 13.7% | |
| Residual momentum | 20.0% | 12.8% | |
| Divided by swings | 8.1% | 6.8% | -29 / -10% |
| Stocks at random | 11.1% | 8.0% | |
| S&P 500 at the size of the first account | 14.8% | 13.1% | |

This is the most promising line in the project, and the conditions made it earn less. Its lead over the market is still within luck.

**Early turns.** Since 2021, 44% to 73% of turns were confirmed, usually after 6 to 17 sessions. None of the five kinds beat similar stocks. Weak-to-strong and selling-to-buying did worse in both periods, beyond luck.

**Breakouts.** Waiting for confirmation avoids most false breakouts but misses about 30% of the real ones. The result was no better. Buying a retest was no better either.

**Waves.** Since 2021, the 20 best each day:

| Sessions | Right, learned list | Right, usual formation | Made for each, after costs |
|---|---|---|---|
| 5 | 32.0% | 26.6% | -0.24% |
| 10 | 33.9% | 28.6% | -0.21% |
| 21 | 35.8% | 31.4% | -0.10% |
| 42 | 37.3% | 33.3% | +0.12% |
| 63 | 37.9% | 34.0% | +0.32% |

"Right" means one unit in its direction before 0.75 units against it. Of large rises over 42 sessions, 41% had a formation before they began, 46% were seen about 11 sessions late and 13% never. A list of 20 catches about 14% of waves. Formations did slightly worse than similar stocks without one.

## 5. From the board of Dec 31, for the open of Jan 4

**Market: weak bearish, for two sessions, not yet confirmed** (before: stress). The S&P 500 is 1.5% below its 200-day average and 36% of stocks are above their 50-day average.

2,186 leads in all: 0 validated, 190 paper, 625 research, 1,371 observation. The board shows 39 stocks as buys and 41 as shorts; counted by their best state: 62 ready, 7 approaching, 6 forming, 5 deteriorating.

| Side | Stock | Kind, sessions | Class | State | Rank in its kind | Close | Wrong at | Target | Its group |
|---|---|---|---|---|---|---|---|---|---|
| Buy | S | Sector leader, 42 | Paper | Ready | 1 of 160 | 39.29 | 31.43 | 55.05 | accelerating |
| Buy | RBRK | Emerging wave, 63 | Paper | Ready | 1 of 46 | 167.97 | 134.38 | 260.92 | accelerating |
| Buy | LSCC | Pullback, 5 | Paper | Ready | 1 of 15 | 175.84 | 164.24 | 199.05 | lagging |
| Buy | BB | Sector leader, 42 | Paper | Ready | 2 of 160 | 14.34 | 11.75 | 19.52 | accelerating |
| Buy | UTI | Emerging wave, 63 | Paper | Ready | 2 of 46 | 27.70 | 22.16 | 43.59 | recovery |
| Buy | CHWY | Pullback, 5 | Paper | Ready | 2 of 15 | 25.51 | 23.89 | 28.74 | emerging leadership |
| Buy | QMCO | Sector leader, 42 | Paper | Ready | 3 of 160 | 22.85 | 18.28 | 40.10 | recovery |
| Buy | NTSK | Momentum, 63 | Paper | Ready | 4 of 145 | 43.72 | 34.98 | 70.03 | accelerating |
| Buy | CMBT | Momentum, 63 | Paper | Ready | 5 of 145 | 21.86 | 18.96 | 27.65 | emerging leadership |
| Buy | WEN | Momentum, 63 | Paper | Ready | 6 of 145 | 10.20 | 8.16 | 14.48 | deteriorating |
| Buy | SAIL | Emerging wave, 63 | Paper | Approaching | 3 of 46 | 29.45 | 23.56 | 44.36 | accelerating |
| Buy | INSW | Emerging wave, 63 | Paper | Approaching | 4 of 46 | 117.76 | 99.14 | 155.00 | emerging leadership |
| Buy | FEIM | Pullback, 5 | Paper | Forming | 3 of 15 | 94.56 | 83.88 | 115.91 | recovery |
| Buy | RLAY | Pullback, 5 | Paper | Forming | 4 of 15 | 24.72 | 23.29 | 27.57 | emerging weakness |
| Buy | ENOV | Pullback, 5 | Paper | Deteriorating | 5 of 15 | 26.78 | 24.63 | 31.08 | accelerating |
| Short | FCEL | Strength turning, 21 | Research | Ready | 1 of 116 | 5.52 | 6.62 | 2.90 | lagging |
| Short | CAMT | Momentum, 63 | Research | Ready | 1 of 111 | 75.50 | 90.60 | 41.83 | lagging |
| Short | LEGN | Compression, 10 | Research | Ready | 1 of 215 | 15.13 | 16.62 | 12.14 | emerging weakness |
| Short | VCTR | Trend, 42 | Research | Ready | 1 of 4 | 101.64 | 111.38 | 82.17 | lagging |
| Short | AXTI | Emerging wave, 63 | Research | Ready | 1 of 136 | 30.65 | 36.78 | 2.64 | lagging |
| Short | PRM | Emerging wave, 21 | Research | Approaching | 3 of 121 | 27.64 | 30.80 | 21.32 | lagging |
| Short | CC | Emerging wave, 10 | Research | Approaching | 4 of 159 | 10.47 | 11.17 | 9.07 | lagging |

None of these is a validated trade. "Paper" means its strategy made money in both past periods. "Research" means it did not, or its entry is not good now.

Turning that evening, described only: strength PODD, AGNC; quiet to expansion FCX, HBM, CHRW; selling to buying GFI, FLEX, NFLX; recovery ADMA, COST, WMT; group turning up FCX, TECK, SCCO.

## 6. Paper accounts

Three accounts of $200,000 start at the open of Jan 4: buys of class paper, all buys, and shorts as research. First orders: 29 buys of class paper, 51 buys of all classes, 51 shorts. The rest were passed over because the account was at its limits; the reason is kept for each. A strategy needs at least 60 finished evenings, so no verdict is possible before spring.

## 7. Limits

- **Open fault.** Three of about 180 repeated study runs went wrong by themselves: two stopped on an empty date, one differed in the fifth decimal. Reading the files, the number of threads and the opening steps were ruled out; the cause is not found. Every figure here comes from separate runs that agree in every byte, and the script refuses anything else.
- Past years had all been looked at before.
- Market states change often: 376 times since 2017, 75 times when confirmation is required. Several states have few separate episodes, so their results are weak evidence.
- In the lab, results "if confirmed" know the future. They cannot be traded.
- Borrowing costs of the past are estimates.
- On a phone the side menu leaves little room, as before.

## 8. Next

1. **Momentum as it is, with a cap on its falls.** It is the only line ahead of the market in both periods. One rule, fixed before testing: size by the recent swings of the account itself, not of each stock. Judge fall and return together.
2. **Use the wave forecast for size of move, not direction**: set the target distance and holding time of momentum buys with it.
3. Let the paper accounts run without changes. They are the only unseen evidence.
4. Find the cause of the open fault in section 7.
5. Shorts: only as a matching side to a momentum buy in the same group, not alone.

## 9. Tests and how to repeat

2,757 tests pass, 2 are skipped. New ones cover doubtful prices, the account book, the checks before "validated", market, group and stock states without look-ahead, ranks, first orders and the two-run rule.

```
python scripts/run_phase8_ideas.py   # then the parts of run_phase8.py, twice, into two folders
python scripts/ship_phase8.py FIRST SECOND 2027-01-01
python scripts/precompute_board.py
```

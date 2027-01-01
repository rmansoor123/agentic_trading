# Phase 5.1 and 6: rules, written before any result (2027-01-01)

Request: `2027-01-01-user-phase-5-1-and-6.md`. Periods as in Phase 5: 2017 to 2020 and 2021 to 2026. Both were examined in earlier phases: they show consistency, not proof. Only records written before the next open are independent.
Horizons everywhere: 5, 10 (swing), 21, 42 (momentum), 63 (position) sessions.

## Part A. Phase 5.1
| # | Repair | Rule from now on |
|---|---|---|
| 1 | Outcomes | Only states clean, halted, ended count (`outcomes.USABLE`). Anything else has no return, in every study, journal and list. One function does it: `outcomes.believed` |
| 2 | Settlement | By security and horizon. A usable result is written once. An unresolved one is written too, and asked again every evening; a later answer is a new version, the old line stays |
| 3 | Wave account | Buys come only from stocks qualified upwards, shorts only from those qualified downwards, each in its own order. In both: in neither. Fewer than asked: the rest stays cash |
| 4 | Models | The five-day logistic model, and the logistic model at every horizon, join the forward test |
| 5 | Horizons | All five in factors, waves, lists, forward test |
| 6 | Limits | Defaults: one stock 4% of equity, one short 2%, one sector 25% gross, gross 200%, net within 30% (long and short), stocks under $20M a day not bought or shorted, probably hard to borrow not shorted. Applied at the decision and again at the fill |
| 7 | Records | `prospective`: written before the open, never changed. `reconstructed`: worked out later from kept scores. Accounts keep the equity first written for each day, next to today's recalculation |
| 8 | Parity | The nightly code must give the study's scores, qualifications and lists of 20 on past evenings |
Each repair has a test that fails on the old code. Its effect on Phase 5 results is measured.

## Part B. Four engines
All inputs are known at the close. An input becomes a place among the day's tradable stocks (-0.5 to 0.5); an unknown one counts as 0 and lowers the coverage. Direction is the plain average of an engine's places. No weight is fitted. Strong: top fifth of the day; against: bottom fifth.

| Engine | Idea | Direction from | Movement from | Main horizon |
|---|---|---|---|---|
| Strength turning | Investors move into a stock step by step, so a change in relative strength goes on for a while | Strength over 21 sessions minus that of the 63 before, against market, sector and industry (own swings); strength line closer to its 63-day high than the price; return beyond the market on the market's down days, 42 sessions | size of the turn | 21 |
| Compression and expansion | Quiet trading stores disagreement; the side that breaks out first has the news | Place in the 20-day range times volume, weighted by how compressed the stock was three sessions before; a failed breakout of the last 10 sessions counts the other way | compression, volume growth | 10 |
| Catalyst repricing | Prices take weeks to take in a report | Surprise against price, move on the report beyond the market, drift since, beats among the last four, last day of 10% on double volume; fades to nothing over 63 sessions | size of the report move | 10 |
| Sector and leadership | Strength spreads inside an industry, and leaders stay leaders | Sector 63, industry 21, change in the industry's breadth, new highs minus new lows in the industry, place in the industry, share of 63 sessions among its leaders | size of the industry's lead | 42 |

Each also gives: sessions in a row strong (persistence), change over 5 sessions (acceleration), coverage. Guidance has no dated history here: shown from headlines, never scored.

**Fusion.** (a) plain average of four; (b) count: engines strong for minus strong against; (c) learned, four engines and the same times the market's trend; (d) learned, engines with the 15 factors. Learned year by year on the past, brake 0.02 as before. Ablation: each engine left out. A learned one is used for the board only if it orders better than (a) with a range above zero in both periods at two horizons or more.

## Part C. Waves 4.0
Types: short 5 to 10 (micro wave), medium 21 to 42 (short wave), extended 63 (medium wave). States from the existing stages: formation; ignition; acceleration (expanding, and faster than the window before); continuation (expanding otherwise); deceleration (mature by pace); exhaustion (mature by distance); failure or reversal (failed or decaying).
**Large move**, four measures, never mixed: absolute 10, 15, 20, 25, 30% by horizon; beyond the market and beyond the sector, three quarters of that; in own swings, twice the usual swing times the root of the horizon. Main label as before: absolute and own swings together.
**Plan** for every stock, side and horizon: one unit is the usual daily swing times the root of the horizon. Next open; not filled when it opens more than 1.5 daily swings beyond the close. Stop 0.75 units (at most 20%), target 1.5 units, else the last close. Both on one day: the stop first.
Studied: waves, failed formations, false breakouts, look-alikes that did nothing, matched others; lists of 5, 10, 20, 50, 100.

## Part D. Board
Categories are fixed conditions, the same in the past and tonight (`alpha/board.py`). A stock can be on one side only.
| Class | Rule |
|---|---|
| Observation | A category fits, but fewer than two engines are strong for it, or one is strong against |
| Research candidate | At least two engines for, none against, coverage 60% or more, no report within two sessions |
| Paper-trading candidate | Also: its category, side and horizon made money after costs on average in both periods with its plan or held to the end, 100 cases or more in each; near its entry; not probably hard to borrow |
| Validated | Also: its range was above zero in both periods after correction, and 20 finished forward evenings made money with a range above zero |
| Invalidated | An earlier candidate whose stop was touched, or whose wave failed |

## Part E. Hypotheses, corrected together (Holm, 12)
1. Strength turning orders stocks over 21 sessions. 2. Compression over 10. 3. Catalyst over 10. 4. Leadership over 42.
5. The plain average of four orders stocks over 21.
6. Engines improve the learned 15-factor order over 21.
7. Buys with three or more engines for and none against beat the average stock after costs over 21. 8. The same for shorts.
9. Engines make the early-wave list of 20 more precise, both sides, over 21.
10. Momentum buys (best 20) in a bullish market beat the average stock after costs over 63.
11. Earnings-drift buys (best 20) within 10 sessions of a report beat it over 10.
12. Buys of the five-day logistic model (best 20) among stocks over $200M a day beat it over 5.
Holds: range above zero in both periods and corrected chance under 5%. Everything else measured is exploratory and is called so.

## Changes after a result
- A stock halted on the last day of a plan is now sold at its next open, as in `lab/engine.py`; before, at its last price. Found by comparing the two on the same random trades, not by looking at returns. It changed 6 to 41 of 3,868,319 plans at each holding time; the studies that use plans were run again. No rule, threshold or hypothesis was changed.
- The page shows both measures of past cases (with the plan, and held to the end), because the class "paper-trading candidate" needs only one of the two. The class rule itself is the one written above.

## Settled while building, still before any result of Phase 6
- Surprise is divided by the price adjusted for later splits, as the vendor's earnings are.
- The evidence of a class is counted on past research candidates of the same category, side and holding time, not on everything in the category. "No report within two sessions" uses the report dates as they came.
- Hypothesis 9: the early-wave order plus the plain engine average, each as a place of the day, equal weight, against the early-wave order alone, same qualified stocks.
- Hypotheses 7 and 8: every stock-day that fits counts as a trade held to the end.
- Category conditions and holding times: `src/barstore/alpha/board.py`, as committed with this line.

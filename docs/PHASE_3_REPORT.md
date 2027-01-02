# Phase 3, first version (2026-12-31)

> **Corrected on 2027-01-02.** Dollars traded, company size and ratios to price were wrong before share splits. Not every number here was repeated. See `docs/PHASE_9_1_REPORT.md`, section 1. The text below is as it was written.

Request: `docs/research/2026-12-31-user-phase-3-mvp.md`. Code: `src/barstore/intel/`, `scripts/run_intel_study.py` (study), `scripts/precompute_intel.py` (every night after the lead journal, about 20 seconds, no API calls).
Pages: **All ideas → Ranked opportunities** and **Strategies and lab → Lab**.

## What was found
All numbers are after costs against the average stock over the same days. Learned on 2014 to 2020, checked on 2021 to 2026. Random signals through the same code lose about their trading cost, so the measuring itself adds nothing.

1. **Formation can be ranked, but not yet turned into profit.** A score of 40 known facts puts the right stock first in 62% to 75% of pairs in the check years. For rises that is clearly more than picking calm stocks (52% to 56%); for long falls it is little more (75% against 71%).
   The best tenth ignited and then travelled twice its usual distance about 1.7 to 2.7 times as often as all stocks near a level. Buying all of the best tenth still did not beat the average stock: from -1.4 to -0.1 points in the check years.
2. **The signs of formation alone add almost nothing.** At equal distance from the level, two or three signs change the chance of a breakout by about a point at most. Shrinking swings lower it. Only a growing lead over the market raises it, by 1 to 2.5 points, and beyond luck only for micro waves and short-term falls.
3. **No setup is proven.** Of 48 (six kinds, four holding times, both sides), 12 are open and 36 were behind the average stock in both periods. Buying strength for 5 or 21 sessions costs money: moves of that length tend to come back.
4. **Waves tend to resume more than they end, but this is not confirmed.** Betting on the end lost on both sides, so the opposite was tried: +0.8 and +2.9 points for long buys, +1.0 and +1.5 for long shorts, all within luck. The one allowed look at 2003 to 2013 gave +0.2, +0.6, -0.8 and +0.5.
5. **The overall rank does not sort yet.** The best fifth by rank was 0.3 to 0.4 points ahead in the learning years and 0.0 in the check years. No single score sorted both sides beyond luck.
6. **Sector and industry states are context.** None was followed by a dependable lead over one to three months.
7. **The Daily Book makes money before costs only.** Replayed with companies now gone: +21% a year in 2014 to 2021 and +37% in 2022 to 2026. Its live lists of seven evenings trade 2.2 times the capital a day; at our assumed costs that is about 78% a year, at a third of those costs about 28%.
   A slower version is the most promising thing to test next, because the signal is there in both periods.

## The 14 modules
| Module | What it does now | Limit |
|---|---|---|
| 1 Market | Bullish, bearish, sideways, transitional from trend, breadth and swings; since when; what followed | Few separate bear markets since 2014 |
| 2 Sectors | Strengthening, emerging, fading, weakening, steady for sectors and industries | Today's industry labels are used for the past |
| 3 Stocks | Lead over the market, acceleration, volume on falling days, shrinking swings, trend | Accumulation is read from volume, not from order flow |
| 4 Waves | Formation, ignition, expansion, maturity, decay and failure, four lengths, rises and falls; stages can be skipped | Fixed rules, none tuned |
| 5 Strategies | Which of the 40 agree or disagree tonight; seven pairs that repeat each other | |
| 6 Catalysts | Reports, guidance and other news, insider purchases, each with its time | Headline history only from December 2026, so news is shown and not scored |
| 7 Scores | Potential, direction, readiness, alignment, risk, kept apart | Direction is close to a coin |
| 8 Personas | Momentum, swing, position trader and investor by holding time | Scalpers and day traders need minute data |
| 9 Plans | Entry, price at which the idea is wrong, exits at two and three times the risk, costs, what past trades paid | Costs are assumptions |
| 10 Ranking | First five of each setup, by the plain average of the scores; may show nothing | See finding 5 |
| 11 Leads page | Ranked candidates with what speaks for and against | |
| 12 Lab | Setups, side, holding time, exit, filters, weights; later years closed until asked for; every mix counted | One holding time at a time |
| 13 Journal | Every candidate, shown or not, with the reason; refuses entries after the open; never changed | Starts 2026-12-30 |
| 14 Evaluation | Net result, lead over the average stock, deepest fall, shown against left out, order of each score | Speaks from 50 finished trades |

## Not done
- Finished outcomes for the forward journal: the first open setups run 21 to 126 sessions.
- Guidance and news as a tested signal: no history with times for companies now gone.
- The study data is rebuilt by hand (`scripts/build_lifecycle.py`, `scripts/run_intel_study.py`), not every night. Weights stay as learned on 2014 to 2020.

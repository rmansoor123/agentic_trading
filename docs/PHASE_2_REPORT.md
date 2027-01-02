# Phase 2 (first version 2026-12-30, reviewed and corrected 2026-12-31)

> **Corrected on 2027-01-02.** Dollars traded, company size and ratios to price were wrong before share splits. Not every number here was repeated. See `docs/PHASE_9_1_REPORT.md`, section 1. The text below is as it was written.

The user's instruction, word for word: `docs/research/2026-12-30-user-phase-2-instruction.md`. Page: **Research and journal**.

## The review of 2026-12-31

The user's table is in [research/2026-12-31-user-phase-2-review.md](research/2026-12-31-user-phase-2-review.md). All three High findings were real.

| Finding | What was wrong | What is done now |
|---|---|---|
| 1. Missing data read as a company that ended | Any record that stopped ten sessions early counted as an ending. 1,709 outcomes belonged to companies that still trade. | `lab/endings.py` asks the regulator's daily files whether the stock still traded. 1,226 endings are confirmed; 3,114 are listed as gone by the vendor only, most from before those files begin (August 2018); 141 are unresolved. Unresolved ones give no outcome and no strategy trade. |
| 2. Outcomes joined by row order | True in `store.read`. No published number was wrong, because both files were written in the same order. | Joined on `sid` (symbol and first trading day) and date, one to one. A missing, double or foreign row stops the read. Shuffled files give the same answer. |
| 3. Later data in the journal | The evening table had no end date, and older evenings came from the rebuilt database. | Every table is cut off at the evening, and rows of another day stop the run. A lead written after its open is refused. Checked on the leads of four evenings: 1,458 of 1,460 facts were already right; the other two belong to one stock filed twice. |
| 4. Only chosen leads kept | True. | `data/opportunity/considered.parquet` keeps everybody the lists and strategies looked at, with the reason when not taken. Rows are only added. The page compares both groups. On past data, keeping the five most traded was right for buys (+0.4 points, 0.1 to 0.6) and made no difference for shorts. |
| 5. Missing facts on old companies | True. | Earnings linked to 1,013 more companies that no longer trade, without new data calls. What is known is shown year by year under "Data limits". Still open: industries and statements for about 1,440 companies (about 14,400 calls). |
| 6. Results older than the corrections | True for the lists from before Phase 1. | The 40 rules and five older lists are measured again, see below. The Daily Book followed the same night, see `docs/PHASE_3_REPORT.md`, finding 7. |
| 7. One definition of a big move | True: 30% in 63 sessions. | Five horizons, two kinds of size, and "will it move" apart from "which way" (`opportunity/waves.py`). |

### Two more errors found on the way

- **150 records were second copies** of a company under an older symbol, and 13 living companies were kept under both their old and new symbol. Removed.
- **Nine companies had their history split** between two symbols. Joined.

### What the new results say

**No strategy is graded promising any more.** 14 short was the only one: its lead is now +1.0 points with a likely range of −0.2 to +2.2, so it is inconclusive. 36 short goes from inconclusive to rejected. The other 38 keep their grade.

| Older list | Trades | A trade after costs | Against the average stock | Likely range |
|---|---|---|---|---|
| Leader dip, buy | 5,427 | +0.9% | +0.2 | −0.5 to +0.9 |
| Sector leaders, buy | 7,442 | +0.9% | +0.4 | −1.0 to +1.9 |
| Practice short, strongest | 15,655 | +0.2% | +0.5 | −0.1 to +1.0 |
| Practice short, bigger names | 13,431 | +0.2% | +0.4 | −0.1 to +0.9 |
| The same with a 20% stop (Morning plan) | 14,339 | 0.0% | +0.2 | −0.2 to +0.6 |
| Jump fade without its news filter | 12,366 | −3.6% | −0.2 | −1.7 to +1.4 |

The short lists earned their whole lead after 2019. The 20% stop halves it. The rule itself is unchanged, as agreed.

**Will it move, and which way.** On 2021 to 2026 the score puts 82% to 85% of pairs in the right order when asked which stock will move by a fixed amount. Usual swings alone reach 80% to 82%. Asked which way, it gets 48% to 54%, close to a coin. The only clear results are at 5 sessions (52%), and no list built on them beats its costs.

## The instruction, point by point

| Asked | State | What there is |
|---|---|---|
| Unconfirmed trading halts | Settled or left out | FINRA's daily files (from August 2018) show whether a stock was known but did not trade. 678 days in 11 stocks are real halts. 161 days in 108 stocks were missing rows, not halts. 357 days in 103 stocks have no proof either way: an outcome that ends on one is left out |
| Questionable corporate actions | Settled or left out | 45 days with an unclear split and 21 unexplained jumps are marked. Every outcome that crosses one is left out |
| Point-in-time opportunity database | Built | 4,864,347 stock-days, 2014 to 2026, companies that no longer trade included. 67 features: market, sector, industry, strength, trend, swings, volume, liquidity, company, catalyst, positioning |
| Forward outcomes | Built | 1 to 252 sessions (nine horizons), from the next open: return, against the S&P 500, sector and industry, best and worst price on the way, daily swings, straightness, first day each level from 5% to 100% was reached |
| Big-move analysis | Done, no usable signal | See below |
| Daily lead journal | Running | Every lead of every list, written before it can trade, never changed, with that evening's facts and its later result |
| Candidates with their limits | Running | Only strategies that made money after costs and beat the average stock. Each shows its test, its limits and what speaks against that stock |

Chance of reaching a target or a stop is given for each strategy's past signals (`opportunity/odds.json`). A chance for one stock on one day needs a model, which the user put off.

## What came before big moves

A big move is 30% within 63 sessions. The rules were fixed before the only look: learn on 2014 to 2020, check on 2021 to 2026.

- **Buys:** the best mix (a strong move on the last report, little profit and few sales for its price) was 8.0 points ahead of the average stock in the years it was picked on, and **3.7 behind** (-9.6 to +1.5) in the years after. Big falls were as frequent as big rises. It failed.
- **Shorts:** no condition was good enough to start with.
- **Conditions one by one:** 50 of 99 kept their direction. Only one did so clearly in both periods: stocks close to their one-year low did worse.
- So jumpy stocks can be found in advance; the direction cannot, with these facts used this way. The study makes no leads.

The study was repeated once after the currency repair below. The conclusion did not change.

## Errors found in Phase 1's data, now repaired

These affected results already reported as final.

1. **Foreign shares under US symbols.** 122 dead records were companies in Kuwait, Vietnam, the Nordics and elsewhere, about 5% of the dead companies' tradable days. Removed.
2. **Companies filed twice** (about 55) and **symbols reused by a new company** (17). Separated.
3. **Statements in other currencies.** Yen or rupee profits were set against dollar market values, so Toyota looked extremely cheap. This touched strategies 36 and 38. Such ratios are now left blank.
4. **Wrong opening prices** in a few records, and dividends restated for later splits. Repaired.

All 40 rules were run again: **no grade changed**. 36 buy went from 0.25 to 0.35 points ahead, 14 short stays at about 1.1.

## Checked

- Data cut off at 2019-03-15 and 2023-08-31 gives the same features as the full data, apart from rounding in one indicator and a few ranks. The second date was checked again on the final version.
- Outcomes equal the shared engine's trades for five horizons, with halts and dead companies (`tests/test_opportunity.py`).
- A second run of the journal on the same evening changes nothing.

## Limits

1. For dead companies the industry is known for 73% of stock-days, earnings for 64%, short interest for 41%. Insiders and news are missing for all, so those three features are shown but never used in a test.
2. 2021 to 2026 has now been looked at. Another profile checked on it would prove less.
3. Industries are today's. Whether a share could be borrowed is unknown. Costs are assumptions.
4. The Daily Book was measured again on 2026-12-31: positive before costs in both periods, not after them (`docs/PHASE_3_REPORT.md`).
5. Leads written before 2026-12-30 got their facts from the database afterwards, as known that evening.
6. A strategy that names more than five stocks has its five most traded written down. The page says how many it named.
7. Splits in the live data are still not repaired. That needs a backup and the user's approval.

## Runs

Evening: `scripts/precompute_journal.py` (30 seconds, no calls). Sunday: `build_testset.py`, `build_opportunities.py` (about 6 minutes, no calls). By hand: `run_mover_study.py`, `rule_odds.py`.

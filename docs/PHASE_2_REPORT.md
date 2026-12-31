# Phase 2, first version (2026-12-30)

The user's instruction, word for word: `docs/research/2026-12-30-user-phase-2-instruction.md`. Page: **Research and journal**.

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
4. The evidence for the older lists (Morning plan, practice, Leader dip, Jump fade) comes from tests before Phase 1.
5. Leads written before 2026-12-30 got their facts from the database afterwards, as known that evening.
6. A strategy that names more than five stocks has its five most traded written down. The page says how many it named.
7. Splits in the live data are still not repaired. That needs a backup and the user's approval.

## Runs

Evening: `scripts/precompute_journal.py` (30 seconds, no calls). Sunday: `build_testset.py`, `build_opportunities.py` (about 6 minutes, no calls). By hand: `run_mover_study.py`, `rule_odds.py`.

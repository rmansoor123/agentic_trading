# Phase 1: is the testing trustworthy? (2026-12-30, after the user's review)

> **Corrected on 2027-01-02.** Dollars traded, company size and ratios to price were wrong before share splits. The studies were repeated; the numbers that count now are in the result files and there. See `docs/PHASE_9_1_REPORT.md`, section 1. The text below is as it was written.

**Closed at the user's request with open items, listed below.** The user's two review messages are in `docs/research/2026-12-30-user-phase-1-review.md`. An earlier version of this report called the phase finished too soon.

## The user's points, one by one

| Point | State | What was done |
|---|---|---|
| Account spends more than it has | Fixed | Purchases are cut to the cash there is, fees included; shorts never exceed the account's value |
| Open past a target or stop | Fixed | The open comes first each day. Open $125, target $120, stop $90: sold at $125 |
| Sold at an old price while halted | Fixed | Sold at the next real open; a stock that never trades again counts at its last price |
| Benchmark at another moment than the exit | Fixed, one approximation | Same open to same moment. For a fill during the day the hour is unknown: middle of that day's open and close |
| Finished trades dropped at the end of the data | Fixed | All trades are kept and labelled (ended, open, too recent). Averages use only trades whose whole holding time is in the data, because stops end first |
| Wrong splits | Repaired in the test data only | 434 did not fit their prices: 169 moved to the right day, 83 dropped, 43 applied twice corrected, 139 left as they were |
| Payouts shown as crashes | Repaired | 167 false crashes in dead companies: 60 records end where the company did, 107 days count as no change |
| Estimated final losses | Tested | A further 30% loss is assumed for failures. With 0% or 70% no result changes by more than 0.01 points |
| Estimated filing dates | Improved | 60 days after a quarter, 90 after December, never before the earnings report. Tested without estimated dates too |
| Missing data on dead companies | Partly | Coverage by strategy and period decides which years count. 63 and 71 get no verdict; earnings and short interest rules count from 2018 |
| Several engines | Done | One rule, `docs/ENGINES.md`, with tests that one trade gives one result everywhere |
| Statistics | Done, except as listed below | Ranges from blocks of months, correction for all 86 rule versions tried, smallest edge a test can find, year by year, both halves, costs halved and doubled, entry a session later, every test written down (`docs/research/experiments.jsonl`) |

## Checked on random rules

On rules without any edge the first ranges held the truth only 87 to 90% of the time instead of 95, so they were widened. On fresh random rules they held it 95 to 97% of the time, and 3 to 5% passed by luck. With 40 trades a month a true edge of 0.5 points a trade is found 93 to 97% of the time, 0.25 points 35 to 52%.

## The 40 rules, after costs

1 promising, 18 inconclusive, 18 rejected in this version, 3 cannot be judged. Counting all 86 tried, none stands out.

- **14, shorting weakness in a strong market:** +0.8% a trade, 1.1 points ahead of the average stock (likely -0.1 to +2.3), in both halves. Not proven: it lost on 2003 to 2013 in an older test.
- **22, leaders in leading industries:** +1.8% a trade, 0.8 ahead (-0.5 to +2.2). Inconclusive. With our market rule it has been 0.6 behind since 2021.
- **25, trend pullback:** -0.1% a trade, 0.5 behind. The plain version is rejected; the user's steps A to I come in later phases.

## Found later, in Phase 2

The test data still held 122 foreign companies under US symbols, about 55 companies filed twice, 17 reused symbols, and statements in other currencies set against dollar prices. All were repaired and the 40 rules run again: no grade changed. Details: `docs/PHASE_2_REPORT.md`. The figures above are from before.

## Not done

1. **Trading costs:** set aside by the user on 2026-12-30. They stay assumptions (0.07% to 0.22% each way, 1% a year to borrow). Two spread estimates from daily prices disagree, so they settle nothing. Whether a share could be borrowed is not known.
2. **Industry and statements for 1,440 dead companies:** about 14,400 vendor calls. `scripts/fetch_delisted_facts.py` resumes where it stopped.
3. **Old earnings records:** the live earnings file seems to hold about 1,550 more dead companies under their old symbols. Linking them (`testset.lend`, as for short interest) may let earnings rules count from 2014. The rules must then be run again.
4. **Insider purchases of dead companies:** the SEC has them free, but its site refused a download without a contact email. Needs the user's decision.
5. **News on dead companies:** none found.
6. **Splits in the live data:** not repaired. Needs a backup and the user's approval. 139 unclear splits remain in the test data.
7. **Older records on the page** (Leader dip, Daily Book, Jump fade) come from tests before Phase 1 and say so. They need a new run.
8. **2003 to 2013** stays unread for every rule but 22 buys and 14 shorts. What trades from 2027 on is unseen by all.

Repeat it: `scripts/build_testset.py`, then `docs/research/code/phase1_final.py` (run, coverage, table), `phase1_power.py` and `wave_odds_corrected.py`.

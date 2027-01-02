# Phase 8.1: corrections before Phase 9 (2027-01-01)

> **Corrected on 2027-01-02.** Dollars traded, company size and ratios to price were wrong before share splits. The studies were repeated; the numbers that count now are in the result files and there. See `docs/PHASE_9_1_REPORT.md`, section 1. The text below is as it was written.

Request: `docs/research/2027-01-01-user-phase-8-1-and-9.md`. Rules, committed before the results: `docs/research/2027-01-01-phase-8-1-and-9-rules.md`, part A.

## What was wrong and what it changed

| | Fault | Now | Effect on results |
|---|---|---|---|
| 1.1 | A run that stopped halfway left files the next run believed: cash or a holding could count twice | The log is the only word on what was written. All files first, its line last, each in one step. What has no line is moved to `orphans/`, never deleted | None: the one evening in the live book was whole, and it is unchanged |
| 1.2 | A stock without prices after the entry was a wave that failed | Ten outcomes; only what was seen is right or wrong | Small, tables below. No conclusion changes |
| 1.3 | The page chose by engines while it named a rank: second place could be shown without first | Of each side, kind and holding time the first 6 by rank, and the first 6 ready | The list shown changes; ranks do not |
| 1.4 | A strategy could become "validated" by itself | Switched off in `trade/promote.py`. Records carry the versions of eight parts and count only for their own | None: nothing had reached it |
| 1.5 | Three of about 180 runs differed, cause unknown | Every study writes fingerprints of inputs, code, packages and settings, and is kept only if two runs agree | Not reproduced, see below |

## 1.1 Account book and journal

`src/barstore/trade/commit.py` writes, `ledger.py` and `paper.py` use it. Before an evening is added, cash, costs, results and positions are worked out again from the entries. If anything does not add up, nothing is added, and the page says so and keeps showing the opportunities.

Tested (`tests/test_broken_runs.py`, 18 tests): a stop before and after every single write, on first and later evenings, each followed by three restarts; the $400,000 case of the review; files without a line; a cut line; a changed file; forged double starts, fills and sales; two runs at once. Each restart gives the same book as a run that was never stopped. With one number changed in a copy of the live book, the board still came out with all its rows and the fault in words.

**The forward accounts.** The evening of Dec 31 is byte for byte as it was: 29, 51 and 51 orders, $200,000 each. From the next evening the accounts ask in the order of the board and keep the whole list of candidates with rank, place and reason (rule version 2). Orders already given keep version 1. Records of Dec 31 have no version stamp, so the page shows them as written by earlier rules and never adds them to later ones.

## 1.2 Waves

Right: one usual move up first. Wrong: three quarters of one down first, neither in the whole time, or gone from the exchange. Everything else has no label. Order of events as in the trades: an open beyond a level counts at the open, both levels on one day count as the stop.

| Sessions, period | Formations | Target | Stop | Expired | Left the exchange | No price, halted or doubtful | Could not be entered | Time not over | Called failed, now no label |
|---|---|---|---|---|---|---|---|---|---|
| 5, 2017 to 2020 | 139,646 | 36,208 | 48,455 | 53,134 | 119 | 8 | 1,722 | 0 | 1,094 |
| 5, 2021 to 2026 | 241,324 | 62,731 | 90,521 | 83,291 | 162 | 32 | 3,073 | 1,514 | 1,973 |
| 10, 2017 to 2020 | 139,646 | 40,135 | 49,268 | 48,244 | 264 | 13 | 1,722 | 0 | 1,087 |
| 10, 2021 to 2026 | 241,324 | 67,268 | 94,472 | 73,645 | 392 | 63 | 3,073 | 2,411 | 2,006 |
| 21, 2017 to 2020 | 120,495 | 39,091 | 43,673 | 35,793 | 479 | 17 | 1,442 | 0 | 937 |
| 21, 2021 to 2026 | 198,367 | 60,288 | 79,532 | 51,876 | 785 | 113 | 2,622 | 3,151 | 1,727 |
| 42, 2017 to 2020 | 120,495 | 43,198 | 43,200 | 31,701 | 913 | 41 | 1,442 | 0 | 898 |
| 42, 2021 to 2026 | 198,367 | 63,401 | 79,137 | 46,449 | 1469 | 177 | 2,622 | 5,112 | 1,679 |
| 63, 2017 to 2020 | 71,652 | 26,399 | 25,425 | 18,172 | 642 | 38 | 976 | 0 | 628 |
| 63, 2021 to 2026 | 116,916 | 37,463 | 44,986 | 26,632 | 1080 | 114 | 1,559 | 5,082 | 994 |

The learned list of 20, before → after:

| Sessions, period | Right | All formations right | Large waves it holds | A trade after costs | Against the average stock |
|---|---|---|---|---|---|
| 5, 2017 to 2020 | 32.83% → 33.05% | 26.45% → 26.38% | 14.89% → 14.83% | -0.12% → -0.12% | -0.31% → -0.30% |
| 5, 2021 to 2026 | 32.03% → 32.02% | 26.58% → 26.50% | 13.21% → 13.10% | -0.24% → -0.23% | -0.27% → -0.26% |
| 10, 2017 to 2020 | 35.53% → 35.56% | 28.89% → 28.81% | 14.75% → 14.64% | +0.07% → +0.07% | -0.34% → -0.34% |
| 10, 2021 to 2026 | 33.95% → 33.93% | 28.59% → 28.53% | 13.02% → 12.93% | -0.21% → -0.21% | -0.26% → -0.26% |
| 21, 2017 to 2020 | 37.26% → 37.13% | 31.96% → 31.93% | 14.57% → 14.42% | +0.34% → +0.35% | -0.52% → -0.52% |
| 21, 2021 to 2026 | 35.80% → 35.59% | 31.36% → 31.32% | 13.83% → 13.68% | -0.10% → -0.11% | -0.25% → -0.26% |
| 42, 2017 to 2020 | 40.94% → 40.75% | 34.95% → 34.92% | 14.64% → 14.49% | +1.17% → +1.16% | -0.74% → -0.74% |
| 42, 2021 to 2026 | 37.31% → 37.23% | 33.32% → 33.29% | 13.55% → 13.46% | +0.12% → +0.12% | -0.24% → -0.24% |
| 63, 2017 to 2020 | 43.02% → 42.80% | 35.38% → 35.42% | 12.11% → 12.04% | +2.44% → +2.48% | -1.01% → -0.99% |
| 63, 2021 to 2026 | 37.90% → 37.92% | 34.01% → 34.01% | 12.85% → 12.83% | +0.32% → +0.31% | -0.23% → -0.23% |

Most of what lost its label could not have been bought: no trade at the next open, or it opened too far away. Stocks that truly stopped without proof were few. Phase 8 still has 0 of 16 hypotheses.

## 1.3 Ranking

- The best 6 of every list by rank are always shown, and nothing is shown while a better one of its kind is not.
- A stock may stand in several lists; on the page it is one row, best first. An account holds it once.
- What an account did with a candidate, and why, is in the details of each lead.

## 1.5 Repeating runs

- The Phase 8 study with the corrected waves, twice: all 13 files identical. Phase 9, twice: all 6 files identical. Wave study of Phase 9, 40 more runs, four at a time: all identical.
- The old fault did not come back, so **its cause is still not known**. It is kept out by the rule that two runs must agree. That shows a run can be repeated, not that its method is right.

## Commands

```
.venv/bin/python -m pytest -q tests/test_broken_runs.py tests/test_wave_outcome.py tests/test_rank.py tests/test_versions.py tests/test_promotion.py
.venv/bin/python scripts/run_phase8.py waves DATA/opportunity DATA/lab/phase7 OUT 42      # and 5, 10, 21, 63; twice
.venv/bin/python scripts/ship_phase8.py OUT SECOND 2027-01-01
```

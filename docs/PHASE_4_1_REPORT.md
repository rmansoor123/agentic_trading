# Phase 4.1: repairs, and what they changed (2027-01-01)

> **Corrected on 2027-01-02.** Dollars traded, company size and ratios to price were wrong before share splits. Not every number here was repeated. See `docs/PHASE_9_1_REPORT.md`, section 1. The text below is as it was written.

Request: `docs/research/2027-01-01-user-phase-4-1-and-5.md`, part A. Rules and acceptance gate, written before any result: `docs/research/2027-01-01-phase-4-1-and-5-rules.md` (four changes made after seeing a result are listed at its end). No threshold was changed to get a better result.

## The answer
**The gate is passed, and the old conclusion stands: no reliable edge.** One thing got worse. The Daily Book account had looked better than it was: +39.9% a year since 2022 is now **+17.5%**, with a range from +3% to +206%, and five of its nine tests under other costs, delays, sizes or endings end wiped out.

## The ten repairs
| # | What was wrong | What it does now | Code |
|---|---|---|---|
| 1 | A whole strategy could never be called profitable: only conditions were ever tested for it | Whole strategies are a family of their own. Four separate answers: money, lead over the average stock, return for its risk, confidence | `intel/matrix.py` grade, confirm |
| 2 | Limits were checked at the decision, not at the price paid. A gap could break them | Sales first. New positions are cut to the cash and room there is at the fill, after costs, in whole shares. Margin call under 30% equity | `book/account.py` run |
| 3 | The account used the last price ever known and the later list of departures. Real jumps beyond halving or doubling were cut off | Nothing after a day is read on that day. Real jumps count; a jump the trading does not confirm counts as none | `book/account.py` load, unbelievable |
| 4 | Money of a stopped stock came back after ten sessions | It stays tied until the stock trades again, or its ending is proven | `book/account.py`, `lab/engine.py` |
| 5 | "May be counted" was frozen on the day a trade ended | The result is kept as first written; whether it counts follows the calendar | `intel/forward.py` settle |
| 6 | A wave with a hole in its prices counted as "no wave" | Yes, no or unknown; unknown counts nowhere | `intel/answers.py` follow |
| 7 | Orders were compared within a month, among filled trades only | Within the evening, among everybody, filled or not | `intel/matrix.py` rankers, `intel/study.py` |
| 8 | Study, account and journal each had their own costs | One file for all. A hard case for borrowing (1%, 10% or 50% a year), and a label: probably easy, not known, probably hard | `lab/execution.py` |
| 9 | No proof that the system would see an edge if there was one | Made-up markets: a good rule is called positive, a bad one negative, at most 5 of 100 random ones get through | `tests/test_phase41.py` |
| 10 | | All studies run again, below | `scripts/run_phase41.py` |

## The gate
| Check | Result |
|---|---|
| G1 A test for every repair that fails on the old code | 18 tests, all fail there. Four fail on a wrong result, 14 because the repaired function or field did not exist, which proves less |
| G2 Limits on real data | 124 account runs: lowest cash of buys only 0.0; gross value after adding risk at most 2.0 times the equity |
| G3 Nothing later is used | Data cut off on 2019-12-31 and 2023-06-30: three accounts each identical; 0 of 1,843,420 known wave labels different |
| G4 Made-up markets | Passed |
| G5 Six past evenings replayed with the nightly code | 3,775 of 3,778 trades the same (99.9%). Three differ by 1.1 points each (AFG, FHN twice); I did not trace why |
| G6 All tests | 2,578 passed, 2 skipped (2,579 after Phase 5) |

G3 failed on its first run. The check had thrown away later splits, which are needed to read old dividends, and one label of 590,086 hung on a rounding error. Both are fixed.

## Before and after
| Study | Before | After |
|---|---|---|
| Strategy and condition pairs judged | 1,951 | 1,950 |
| Looked good in 2014 to 2020 (by luck) | 34 (21 to 35) | 27 (16 to 29) |
| Ahead again, and passed the correction | 16 and 0 | 15 and 0 |
| Lose money / undecided / make money | 575 / 1,376 / 0 | 588 / 1,362 / 0 |
| Against the average stock: behind / undecided / ahead | not separate | 674 / 1,276 / 0 |
| Whole strategies (88): lose / undecided / make money | could not be positive | 31 / 55 / 0 (2 too few) |
| Ten hypotheses supported | 0 | 0 |
| Setups behind the average stock in both periods (48) | 36 | 38 (now also buys of waves resuming, 21 sessions, and of trends continuing, 63 sessions) |
| Orders of an evening's setups that sort in both periods and make money | 0 | 0 |
| 21-session wave labels | | 5,757 of 9,632,404 changed, 5,706 of them now unknown |
| Large move, 21 sessions, right order | 67.6% | 67.6% |
| Direction, 21 sessions, right order | 51.1% | 51.1% |

**Daily Book, long and short, a year after costs.** To 2021, then since 2022:

| Version | Before | After |
|---|---|---|
| A 21st a day (chosen on the first period) | +2.4%, +39.9% | +3.1%, **+17.5%** |
| A 21st a day, twice the costs | -8.9%, +19.0% | -7.9%, **wiped out** |
| A 21st a day, hard borrowing | not tested | -3.5%, **wiped out** |
| A 21st a day, starting with $50,000 | +3.0%, +33.5% | +3.3%, **wiped out** |
| A 21st a day, one day later | +0.9%, +38.5% | +1.5%, +17.2% |
| A tenth a day | -7.3%, +17.0% | -6.4%, **wiped out** |
| Every month, names kept | +1.7%, +18.6% | +1.5%, +15.2% |
| Over $50M a day, names kept | +1.6%, +7.2% | +1.9%, +7.6% |
| Buys only, over $50M a day | +12.8%, +8.6% | +12.8%, +8.6% |
| S&P 500 fund | +14.8%, +10.4% | same |

**Why.** SMX, a stock trading about $150,000 on a usual day, went from $5.91 to $331.98 in seven sessions (November 25 to December 5, 2025). The old code cut each day's rise off at a doubling. The short then falls back, so a run survives or not by a hair. That is the finding: shorting many thinly traded stocks without a limit on any one is one squeeze away from ruin.

## What is still assumed
- Costs, and above all borrowing, are estimates. We have no record of real borrowing fees or of whether shares could be had.
- A halt is only known to have ended when prices come back.
- The years to 2026 have been looked at in every phase. They show consistency, not proof.

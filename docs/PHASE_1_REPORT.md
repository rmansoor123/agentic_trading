# Phase 1: is the testing trustworthy? (2026-12-30)

**Answer: it is now, for daily prices. It was not before.** The corrections did not turn any failed strategy into a winner. One short rule stands out and goes forward as promising.

## What was wrong, and what was done

| Fault | How large | Now |
|---|---|---|
| No company that stopped trading was in the data | 1,794 of 4,786 stocks tested since 2012 (37%) were missing | 4,623 dead companies added to a separate test data set (Lehman, Enron, SVB, Twitter and others) |
| Company reports used before they were published | 1 in 8 filings, about five weeks early | A filing dated within 15 days of the quarter's end counts as public 60 days after it |
| Earnings dated on the last day of the period | 29,442 of 926,870 | Left out |
| Stocks picked again at a month end were skipped | Sector leaders: 5,764 trades instead of 7,646 | Renewed at the open after each month end |
| Buying at the next close, stops only at the close | All rules | Bought at the next open; stops fill during the day, or at the open after a gap |
| No trading costs | All rules | 0.07% to 0.22% each way by how much the stock trades, and 1% a year to borrow for shorts (assumptions) |
| Failed companies closed at their last price | Every failure | A further 30% loss (the figure from Shumway's 1997 study of failed listings) |
| Price jumps over 150% dropped | Flattered shorts | Real ones count; 229 dead symbols that mixed two companies' prices are left out |

## The engine's own exam

- The user's 14 checks are automatic tests and all pass. Twelve faults put in on purpose were all caught.
- Random rules on real prices: 0 of 120 looked like winners.
- Rules with a known edge, 40 trades a month: an edge of 1 point a trade was found every time, 0.5 points 45% of the time, 0.25 points 5%. With 150 trades a month 0.5 points was found 98% of the time. So small edges in rules that trade seldom can still be missed.

## What it does to the 40 existing tests (2014 to 2026, rules unchanged)

After costs 20 of 40 still made money, mostly buys in a rising market. Against the average stock over the same days: **1 promising, 21 inconclusive, 18 rejected in this version.** The older results are kept beside the new ones on the page.

- **Weakness in a strong market, short:** +0.9% a trade after costs, 1.1 points ahead of the average stock, in both halves, t 2.5. Dead companies made it stronger, because it had been missing the ones that failed. Against it: it lost money on 2003 to 2013 (without dead companies), and its worst trade lost 176%.
- **Leaders in the leading industries, buy:** +1.8% a trade, 0.75 ahead, but only 0.2 ahead since 2021. Inconclusive.
- **Trend pullback, buy:** -0.15% a trade after costs, 0.4 behind. Costs took more than its whole profit. The base rule is rejected; the steps A to I test better versions in later phases.

## What is not solved

- 1,440 of 2,225 dead companies still lack an industry and statements, but they are the ones that traded least: 30% of all days on which dead companies could be traded since 2002. The rest needs about 14,400 vendor calls, on another day.
- Insider, short interest and news data hold only living companies, so numbers 63, 65 and 71 are still flattered or unclear.
- Costs are assumptions; real spreads are not stored. Shares that cannot be borrowed are not known.
- 121 wrong splits in the living data are not repaired. The two that moved a tested stock the most (CSAN, AGNT) are left out of the tests.
- Three dead companies (BPY, EQC, MIC) show a false crash where they paid their holders out.

Repeat it: `scripts/fetch_delisted.py`, `scripts/fetch_delisted_facts.py`, `scripts/build_testset.py`, then `docs/research/code/audit_data.py`, `phase1_report.py` and `phase1_power.py`.

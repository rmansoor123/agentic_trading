# Phase 6.1: six corrections before managing trades (2027-01-01)

> **Corrected on 2027-01-02.** Dollars traded, company size and ratios to price were wrong before share splits. The studies were repeated; the numbers that count now are in the result files and there. See `docs/PHASE_9_1_REPORT.md`, section 1. The text below is as it was written.

Rules: `docs/research/2027-01-01-phase-6-1-and-7-rules.md`, part A. Both test periods, 2017 to 2020 and 2021 to 2026, had been looked at before.

## The answer

All six faults were real and are repaired. **No conclusion of Phase 6 turned around**, but one became weaker. Counting each idea once instead of every evening, only **four** of 12 buy categories made money in both periods with their plan, not nine of 13. All four still made less than the average stock since 2021. Every short category still lost in both periods.

## The corrections

| # | What was wrong | What it does now | Test that guards it | What it changed |
|---|---|---|---|---|
| 1 | The past board left out stocks about to report, by dates nobody knew then | The past and the nightly class read no report dates. A coming report changes the word on the page to "Reports earnings first". Each evening's schedule is now kept, so the rule can be tested later | `test_no_class_of_the_past_or_of_tonight_reads_a_report_date` | 63,690 stock-days (2.7%) had been left out. Average a case with its plan, all categories: -0.232% and -0.583% before, -0.228% and -0.584% after. No category changed sign |
| 2 | The average stock was fixed before every stock had settled | A stock's return and the average are kept apart. The average says how many stocks it should have and how many it has; later ones are new versions; an evening counts only when complete | `test_a_partly_settled_evening_is_not_an_evaluated_one` and two more | Nothing published changes: no live evening had finished |
| 3 | A stock that stopped trading was closed at its last price | Without proof that the company left: still held, or no result. Days and borrowing run to the real exit | `test_a_stock_that_never_trades_again_has_a_price_only_with_proof` and three more | Of 2,248,747 past trades: 736 have no result, 231 cross a doubtful price, 75 were sold after their time, 37 were halted at the end |
| 4 | An account could pass 30% between buys and shorts when one side did not open | Every limit is checked at the order and again at the fill. Breaches by prices alone are counted and cut back | `test_net_exposure_holds_at_the_fill_whatever_the_open_does`, `test_random_markets_never_pass_a_limit_by_an_order` | 15 limited accounts run again: a year's return moved by at most 0.6 points. A constructed case went to 90% before |
| 5 | Results of one way to trade vouched for another | The name of a strategy holds category, side, time, entry, stop, exit, size and its numbers. Past and paper results count only for the same name | `test_evidence_of_another_strategy_is_none`, `test_the_shipped_evidence_belongs_to_the_plans_in_use` | Research cases "held to the end" no longer support a lead that has a stop |
| 6 | The same idea counted every evening; missed moves only at 10 and 21 sessions | A lasting number for each opportunity; stocks and records counted apart; missed moves at 5, 10, 21, 42 and 63, also against what the page showed; past and nightly lists go through one function | `test_history_and_evening_take_the_same_stocks`, `test_an_opportunity_keeps_its_number_and_a_later_one_gets_its_own`, `test_missed_moves_at_every_holding_time_and_on_the_page` | 2,156,504 stock-days were 669,764 opportunities |

## Is the nightly list the one that was tested?

For Dec 28, 2026 the nightly program and the study name the same stock, side, category and holding time in 774 of 793 cases. The other 19 stand at a threshold. The nightly program uses the final chance model; the study used, for each year, only what was known before it.

For Dec 30 it was 798 of 824. The reason is the study's data: its last day was downloaded before final volumes were out, and 1,225 volumes differ. No earlier day is affected, and trades begun on that day have no result yet.

## What stays open

- Past report schedules do not exist here, so "wait for the report" cannot be tested on the past.
- 736 trades have no result. They are shown as that and are in no average.

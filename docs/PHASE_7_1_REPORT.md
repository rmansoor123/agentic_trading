# Phase 7.1: corrections to Phase 7 (2027-01-01)

> **Corrected on 2027-01-02.** Dollars traded, company size and ratios to price were wrong before share splits. The studies were repeated; the numbers that count now are in the result files and there. See `docs/PHASE_9_1_REPORT.md`, section 1. The text below is as it was written.

Rules: `docs/research/2027-01-01-phase-7-1-and-8-rules.md`, part A, committed before the reruns.
Everything affected was run again on the same 669,764 opportunities.

## The answer

- **No conclusion of Phase 7 changed.** No plan beats the plan in use, and no account went from gain to loss or back.
- **Some accounts did change**, mostly of shorts: they had booked gains and losses on prices nobody could trust.
- **Strategies can no longer become "validated" easily.** None is.

## 1. What was wrong and what is there now

| Fault | Now | Tests |
|---|---|---|
| A trade that crossed a doubtful price could still be sold and booked | It has no exit and no result. Its value stands still, its money stays tied and it still counts under the limits. Past and paper trades use the same code | `tests/test_account_truth.py` |
| The paper account was worked out anew each evening from recent ideas | An account book that is only added to, one chained file each evening. Holdings are followed until they end. Checked over 100 sessions and more | same |
| A later price change could change a written result | The written result stays. The difference is a separate correction with its reason | same |
| 20 evenings could make a strategy "validated" | Ten checks, among them 60 finished evenings, 100 trades, 30 independent cases, six holding periods in a row, and a better return for its risk than the S&P 500. The page shows how many are met. Nothing starts real trading | `tests/test_promotion.py` |
| Ideas seen before showed tonight's prices as if they were the order | The first order stays. Signal price, entry, simulated fill and price now are shown apart | `tests/test_board_regimes.py` |
| Stock links led to a page that does not exist | They open Research for that stock | checked in the browser |
| The board waited for files it did not need | It is built without them and says what is missing. Tried without named strategies, industries and the earnings calendar: 152 opportunities shown instead of 153 | sandbox run |

Results are called settled, open, stale, unresolved or corrected, each counted apart.

## 2. Before and after

| | Count |
|---|---|
| Trades opened, all plans | 12,345,258 |
| Net results of single opportunities that changed | 0 |
| Exits at a doubtful price, now removed | 1,339 |
| Half sales at a doubtful price, now removed | 21 |
| Account results compared | 640 |
| Changed by more than 0.05 points a year | 225 |
| Changed by more than 1 point a year | 103 |
| Gain became loss, or loss became gain | 0 |

Single results did not change because Phase 7 already left doubtful trades out of its averages. Only the accounts booked them.

**Accounts with the plan in use**, equal sizes, a year after costs. Rows not listed did not change by 0.05 points.

| Account | Period | Before | After | Money tied in unresolved positions at the end |
|---|---|---|---|---|
| Buys, 21 sessions | 2021 to 2026 | 8.44% | 8.35% | 6% |
| Buys, 42 | 2021 to 2026 | 3.30% | 3.30% | 1% |
| Buys, 63 | 2017 to 2020 | 14.21% | 14.21% | 1% |
| Buys, 63 | 2021 to 2026 | 8.28% | 8.28% | 6% |
| Buys, 10 | 2021 to 2026 | -0.15% | -0.20% | 7% |
| Shorts, 10 | 2017 to 2020 | -32.94% | -32.35% | 6% |
| Shorts, 10 | 2021 to 2026 | -23.06% | -20.46% | 25% |
| Shorts, 42 | 2021 to 2026 | -16.92% | -16.84% | 5% |
| Shorts, 63 | 2017 to 2020 | -29.59% | -29.28% | 6% |
| Shorts, 63 | 2021 to 2026 | -18.35% | -15.99% | 23% |

Largest change of all plans: a 10-session short account, 2021 to 2026, from -29.2% to -20.4%. **That is not a better strategy**: more than half of its money ended up tied in positions without a trusted price, so it lost less by trading less. For buys, changes ran from -2.5 to +1.6 points.

The Trade management tab now shows the corrected accounts. The first ones stay in the project's history.

## 3. Limits

- The paper account of Phase 7 and the new account book agree within 0.02 points over 70 sessions.
- The Daily Book, an older account, counts a doubtful day as no move. That is unchanged.
- A short that stays unresolved keeps its borrowing cost up to the last trusted day only.

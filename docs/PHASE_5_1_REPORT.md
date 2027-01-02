# Phase 5.1: corrections (2027-01-01)

> **Corrected on 2027-01-02.** Dollars traded, company size and ratios to price were wrong before share splits. The studies were repeated; the numbers that count now are in the result files and there. See `docs/PHASE_9_1_REPORT.md`, section 1. The text below is as it was written.

Rules: `docs/research/2027-01-01-phase-5-1-and-6-rules.md`, part A, written before the first result. Request: `docs/research/2027-01-01-user-phase-5-1-and-6.md`.
Periods: 2017 to 2020 and 2021 to 2026. Both had been looked at before, so neither is an untouched check.

## The answer

All eight faults were real. Each has a test that fails on the old code. **No conclusion of Phase 5 changes:** no score makes money with buys and shorts together in both periods.

## 1 and 2. What was wrong, what it is now, what it changed

| # | Fault | Now | What it changed |
|---|---|---|---|
| 1 | The forward test counted returns from doubtful prices | One rule for a usable outcome (`opportunity/outcomes.py`), applied when outcomes are read | The past studies had masked them already. The tables hold 217 (5 sessions) to 775 (63) such returns of 4.8 million, on average -6% to -9% |
| 2 | An evening counted as finished when some stocks had settled | Settled by stock and holding time; open ones are followed on | Nothing yet: no cohort had finished |
| 3 | Rising and falling waves were put in one ranking, so a stock found only upwards could be sold short | Two lists, two rankings, no filling up | 0.8% to 2.4% of the short sales were such stocks. Waves, 21 sessions, both sides, without limits: -14.7% and -8.5% a year before, -12.9% and -7.3% after |
| 4 | The logistic model was not followed | Followed at every holding time | 60 cohorts of this kind and others added, see 12 |
| 5 | Waves and lists had 21 and 63 sessions only | 5, 10, 21, 42, 63 everywhere | New results below |
| 6 | No limits in the accounts | Name 4%, short 2%, sector 25%, all positions 200%, net 30%, at least $20M traded a day, hard-to-borrow shares not sold short | Largest name at any time: up to 39% of an account before, 9% after. Largest sector: up to 100% before, 34% after. A position above its limit grew between two renewals |
| 7 | Reconstructed accounts looked like records | Picks and scores are written before the open and never changed. A later correction is a new version. Accounts are labelled as worked out again, next to the value first written | The evening of Dec 31 was kept as it was |
| 8 | Nobody had compared the study with the nightly job | `scripts/reconcile_quant.py` compares them for any evening | Before: 99.85% to 99.94% of wave qualifications the same. Now 2019-05-13: all the same. 2025-04-07: all but one factor (99.0%) and one engine (99.9%) |

## 3. Architecture

No new infrastructure. Changed: `opportunity/outcomes.py`, `opportunity/store.py`, `quant/forward.py`, `quant/waves.py`, `book/account.py`, `scripts/precompute_quant.py`.

## 4. Tests

`tests/test_phase51.py`: 15 tests, all failing on the old code. The whole suite passes; the count is in the Phase 6 report.

## 5 to 9. Accounts with limits, a year after costs

120 runs, all in `data/lab/phase6/accounts51.json`. S&P 500 fund: +15.7% and +13.6%. Average stock: +15.2% and +9.7%.

| Score, sessions | Buys only, 2017 to 2020 | 2021 to 2026 | Worst fall | Buys and shorts, 2017 to 2020 | 2021 to 2026 |
|---|---|---|---|---|---|
| Momentum, 63 | +25.2% | +16.4% | -40% | -0.5% | +8.1% |
| 15 factors, plain average, 63 | +20.0% | +10.7% | -36% | -1.8% | -1.7% |
| Early waves, 63 | +19.8% | +10.9% | -42% | -3.2% | +0.1% |
| Residual momentum, 63 | +18.2% | +11.5% | -46% | -0.9% | -0.2% |
| Logistic model, 63 | +11.2% | +8.1% | -36% | -7.8% | -4.1% |
| Earnings drift, 42 | +19.5% | +3.9% | -51% | -3.7% | -11.8% |
| Logistic model, 5 | +5.2% | +3.7% | -39% | -13.4% | -7.5% |
| Early waves, 5 | -1.9% | -5.5% | -57% | -24.3% | -25.1% |

- **Momentum over 63 sessions, buys only, is the one account ahead of the S&P 500 and the average stock in both periods.** Its range still includes a loss (-2% to +44% a year since 2021), it fell 40% on the way, and it is the best of 30 buy accounts. It deserves the forward test, not money.
- Shorts cost money in nearly every account. The shorter the holding time, the worse.
- **New horizons.** Early-wave lists of 20 at 5, 10 and 42 sessions also find more large moves than chance, and also do not turn them into a dependable profit.

## 10. Waves

Five holding times with their own sizes: a large move is 10% in 5 sessions, 15% in 10, 20% in 21, 25% in 42, 30% in 63.

## 11 and 12. Forward test

Evening of Dec 31, 2026: 1,400 picks in 70 cohorts were written in Phase 5. The repair adds 1,200 picks in 60 cohorts before the open of Jan 4, 2027, and leaves the 1,400 unchanged. First results from 20 finished evenings: early February for 5 sessions, early May for 63.

## 13. Limits

- Borrowing costs are estimates from short interest. No broker data.
- Limits hold when positions are renewed, not every day.
- Dead companies' reports are missing for earnings drift.

## 14 and 15. Next

See `docs/PHASE_6_REPORT.md`, 14 and 15.

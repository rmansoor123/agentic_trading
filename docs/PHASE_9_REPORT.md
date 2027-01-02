# Phase 9: portfolio, risk and where an edge could come from (2027-01-01)

> **Corrected on 2027-01-02.** Dollars traded, company size and ratios to price were wrong before share splits. The studies were repeated; the numbers that count now are in the result files and there. See `docs/PHASE_9_1_REPORT.md`, section 1. The text below is as it was written.

Request: `docs/research/2027-01-01-user-phase-8-1-and-9.md`. Rules and 13 hypotheses: `docs/research/2027-01-01-phase-8-1-and-9-rules.md`, committed before the first result. Corrections to Phase 8: `docs/PHASE_8_1_REPORT.md`.
Periods: 2017 to 2020 and 2021 to 2026, after costs and borrowing. Both had been looked at before, so **this is development evidence; only the accounts followed from now on can confirm it**.

## The answer

- **1 of 13 hypotheses holds, and it is not about money.** With wave facts the size of a momentum stock's move over 21 sessions is forecast somewhat better. Used to choose, size, time or hold, that forecast made no more.
- **Momentum is still the best thing here, and it is not proven.** It beat all 20 accounts of comparable stocks drawn at random in both periods, yet the lead could be luck. Since 2021 it made +16.9% a year against +13.4% for the S&P 500, with twice the swing, so it paid worse for its risk (Sharpe 0.64 against 0.82).
- **Making it smaller when its own swings are high did harm.** The same average size held all the time did better in both periods.
- **Limits on sectors and beta cut the falls**, but a constant smaller size cut them about as much. Since 2021 the limits also paid better for risk; before, not.
- **The index hedge cost more than it gave.** Matched shorts are not answered: a fitting partner was found for 11% of strong stocks.
- **Nothing is validated, and the program can no longer say so.**

## 1. What was built

| Part | Where |
|---|---|
| Risk, stress, old sell-offs, fit of each opportunity, source of results | `trade/risk.py`, `trade/desk.py` |
| Splitting an account's result without a remainder | `book/explain.py` |
| Size of the whole book, beta limit, part hedge, matched shorts, accounts that go on from where they stood | `book/account.py` (baseline gives the same numbers as in Phase 8) |
| Five frozen accounts followed forward | `trade/shadow.py`, `scripts/seed_shadow.py` |
| Study | `scripts/run_phase9.py`, `ship_phase9.py`; lab tab "Portfolio and hedges" |

No second engine, no new data, package or menu item, no order sent anywhere. Sizes by equal risk and by expected swing of the whole were compared in Phase 7.1; they stay in the tab "Trade management".

## 2. The 13 hypotheses

|  | Hypothesis | 2017 to 2020 (range) | 2021 to 2026 (range) | Chance of luck, corrected | Held |
|---|---|---|---|---|---|
| 1 | Volatility-adjusted momentum pays better for its risk | -0.017% (-0.047% to +0.010%) | -0.004% (-0.015% to +0.010%) | 100.0% | no |
| 2 | Risk-constrained momentum does | -0.002% (-0.011% to +0.007%) | +0.006% (-0.003% to +0.017%) | 100.0% | no |
| 3 | Momentum makes more than comparable stocks at random | +0.046% (-0.002% to +0.097%) | +0.051% (-0.012% to +0.125%) | 76.0% | no |
| 4 | Wave facts order the size of moves better, 21 | 0.043 (0.023 to 0.060) | 0.021 (0.007 to 0.034) | 0.3% | **yes** |
| 5 | The same, 42 | 0.043 (0.033 to 0.054) | 0.017 (-0.000 to 0.031) | 7.4% | no |
| 6 | The same, 63 | 0.035 (0.028 to 0.042) | 0.015 (0.002 to 0.026) | 5.4% | no |
| 7 | The largest forecasts with wave facts make more than those without | +0.040% (-0.111% to +0.244%) | +0.020% (-0.184% to +0.233%) | 100.0% | no |
| 8 | A target at the distance forecast with wave facts makes more | -0.013% (-0.107% to +0.088%) | -0.007% (-0.070% to +0.068%) | 100.0% | no |
| 9 | Holding time chosen by the forecast makes more a session | -0.155% (-0.958% to +0.555%) | -0.539% (-1.259% to +0.171%) | 100.0% | no |
| 10 | Sizes by the forecast with wave facts pay better for their risk | -0.001% (-0.005% to +0.003%) | +0.001% (-0.007% to +0.009%) | 100.0% | no |
| 11 | Momentum with a wave starting makes more | +0.543% (-2.299% to +3.571%) | -0.452% (-2.107% to +0.876%) | 100.0% | no |
| 12 | An index hedge pays better for its risk | -0.006% (-0.016% to +0.004%) | -0.009% (-0.017% to -0.001%) | 100.0% | no |
| 13 | A matched short pays better for its risk than the index | -0.001% (-0.002% to +0.000%) | -0.000% (-0.001% to +0.002%) | 100.0% | no |

1, 2, 10, 12 and 13 compare at equal risk, so holding cash cannot win. 3 is a difference a day. 4 to 6 are differences between two correlations. 7, 8 and 11 are a trade, 9 is over 63 sessions.

## 3. Momentum

2017 to 2020 (S&P 500 +15.7% a year, Sharpe 0.83, worst fall -34%):

| Account | A year | Swing | Sharpe | Sortino | Worst fall | Calmar | Beta | Tracking error | Information ratio | Invested | S&P 500 at that size | Turnover | Costs | Months up | Longest below high | Alpha a year (range) | Beyond four factors (range) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Baseline | +24.5% | 26% | 0.98 | 1.37 | -32% | 0.76 | 0.89 | 19% | 0.46 | 88% | +14.8% | 7.4x | 1.2% | 62% | 454 | +10.5% (-9% to +31%) | +5.9% (-6% to +18%) |
| Volatility-adjusted | +11.4% | 17% | 0.71 | 0.95 | -25% | 0.45 | 0.59 | 15% | -0.29 | 65% | +8.2% | 5.7x | 0.9% | 62% | 522 | +2.5% (-10% to +15%) | -0.4% (-9% to +9%) |
| Baseline at the size of: volatility-adjusted | +18.2% | 19% | 0.98 | 1.38 | -24% | 0.77 | 0.64 | 16% | 0.12 | 65% | +10.9% | 5.4x | 0.9% | 65% | 452 | +7.9% (-7% to +23%) | +4.5% (-4% to +13%) |
| Risk-constrained | +19.4% | 21% | 0.95 | 1.33 | -28% | 0.70 | 0.72 | 16% | 0.20 | 72% | +11.6% | 7.3x | 1.1% | 60% | 460 | +7.9% (-9% to +25%) | +4.2% (-5% to +14%) |
| Baseline at the size of: risk-constrained | +20.0% | 21% | 0.98 | 1.38 | -26% | 0.77 | 0.71 | 16% | 0.23 | 71% | +12.0% | 6.0x | 0.9% | 65% | 452 | +8.7% (-7% to +25%) | +4.9% (-4% to +15%) |
| By each stock's swings | +19.4% | 21% | 0.94 | 1.30 | -32% | 0.61 | 0.74 | 16% | 0.21 | 79% | +13.5% | 6.5x | 1.0% | 69% | 461 | +7.7% (-9% to +25%) | +3.8% (-5% to +14%) |

2021 to 2026 (S&P 500 +13.4% a year, Sharpe 0.82, worst fall -24%):

| Account | A year | Swing | Sharpe | Sortino | Worst fall | Calmar | Beta | Tracking error | Information ratio | Invested | S&P 500 at that size | Turnover | Costs | Months up | Longest below high | Alpha a year (range) | Beyond four factors (range) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Baseline | +16.9% | 33% | 0.64 | 0.92 | -44% | 0.39 | 1.15 | 26% | 0.26 | 88% | +13.1% | 8.1x | 1.2% | 53% | 942 | +4.6% (-18% to +28%) | +7.0% (-7% to +22%) |
| Volatility-adjusted | +8.2% | 16% | 0.58 | 0.83 | -28% | 0.29 | 0.57 | 15% | -0.34 | 46% | +6.8% | 4.4x | 0.7% | 53% | 924 | +1.1% (-10% to +12%) | +2.0% (-6% to +10%) |
| Baseline at the size of: volatility-adjusted | +9.7% | 17% | 0.62 | 0.89 | -26% | 0.38 | 0.60 | 16% | -0.22 | 47% | +6.9% | 4.4x | 0.7% | 53% | 941 | +2.2% (-10% to +15%) | +3.5% (-4% to +12%) |
| Risk-constrained | +16.5% | 25% | 0.74 | 1.10 | -34% | 0.48 | 0.86 | 20% | 0.20 | 67% | +10.7% | 7.6x | 1.1% | 53% | 941 | +6.1% (-12% to +27%) | +8.1% (-5% to +23%) |
| Baseline at the size of: risk-constrained | +13.4% | 25% | 0.63 | 0.91 | -35% | 0.38 | 0.87 | 20% | 0.07 | 67% | +10.0% | 6.3x | 0.9% | 53% | 941 | +3.4% (-14% to +22%) | +5.2% (-6% to +17%) |
| By each stock's swings | +15.4% | 25% | 0.69 | 0.99 | -28% | 0.54 | 0.91 | 20% | 0.17 | 78% | +11.6% | 6.7x | 1.0% | 57% | 797 | +4.6% (-11% to +21%) | +6.0% (-4% to +16%) |

- Comparable stocks at random (same day, sector, swings, size; 20 accounts): +12.4% a year (+7.5% to +19.0%), then +5.0% (+0.8% to +12.1%).
- **Better book or more cash?** Compare each variant with "baseline at the size of". The volatility rule loses that comparison in both periods. The risk limits lose it narrowly first and win it later.
- No alpha is beyond luck: every range includes zero.

With more money (an order at most 1% of a day's trading):

| Account | 2017 to 2020 | 2021 to 2026 | Costs a year since 2021 |
|---|---|---|---|
| $100 million | +24.2% | +16.2% | 1.34% |
| $0.2 million | +24.5% | +16.9% | 1.22% |
| $2 million | +24.4% | +16.7% | 1.34% |
| $20 million | +24.8% | +16.8% | 1.43% |
| $500 million | +23.5% | +16.9% | 0.91% |

These numbers assume the cost model holds at any size; above $20 million that is untested.

## 4. What wave facts add to momentum

Correlation of forecast and real size of the furthest move, among the 100 strongest stocks of a day:

| Sessions | Period | Usual swing alone | Chance of a large move (Phase 5) | Swings and momentum (A) | The same with wave facts (B) |
|---|---|---|---|---|---|
| 21 | 2017 to 2020 | 0.431 | 0.556 | 0.518 | 0.561 |
| 21 | 2021 to 2026 | 0.442 | 0.541 | 0.543 | 0.564 |
| 42 | 2017 to 2020 | 0.432 | 0.561 | 0.515 | 0.558 |
| 42 | 2021 to 2026 | 0.440 | 0.527 | 0.538 | 0.554 |
| 63 | 2017 to 2020 | 0.426 | 0.560 | 0.514 | 0.550 |
| 63 | 2021 to 2026 | 0.441 | 0.536 | 0.546 | 0.561 |

What using the forecast made:

| Use of the forecast | 2017 to 2020 | 2021 to 2026 |
|---|---|---|
| Choose 50 of 100: A, then B, a trade | +8.78%, +8.82% | +2.40%, +2.43% |
| Target at the distance: A, B; usual target | +2.45%, +2.44%; +3.81% | +0.84%, +0.83%; +0.69% |
| Holding time by B; always 63 (hundredths of a percent a session, against the average stock) | +3.05; +3.30 | -0.55; +0.44 |
| Sizes: A, B, equal (average by swing) | 0.414, 0.412, 0.432 | 0.225, 0.226, 0.218 |
| Wave starting; other | +6.34%; +5.80% | +2.10%; +2.55% |

The size of a move is not its direction. A better forecast of size did not find better stocks, targets, holding times or moments.

## 5. Hedges

2017 to 2020:

| Account | A year | Swing | Sharpe | Sortino | Worst fall | Calmar | Beta | Tracking error | Information ratio | Invested | S&P 500 at that size | Turnover | Costs | Months up | Longest below high | Alpha a year (range) | Beyond four factors (range) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Long only | +24.5% | 26% | 0.98 | 1.37 | -32% | 0.76 | 0.89 | 19% | 0.46 | 88% | +14.8% | 7.4x | 1.2% | 62% | 454 | +10.5% (-9% to +31%) | +5.9% (-6% to +18%) |
| Index hedge | +18.8% | 22% | 0.89 | 1.26 | -29% | 0.65 | 0.59 | 20% | 0.15 | 55% | +9.9% | 8.7x | 1.3% | 58% | 459 | +9.8% (-10% to +30%) | +5.2% (-7% to +18%) |
| Matched short | +18.4% | 22% | 0.88 | 1.24 | -29% | 0.64 | 0.59 | 20% | 0.14 | 56% | +9.9% | 8.8x | 1.3% | 58% | 459 | +9.6% (-10% to +30%) | +4.9% (-7% to +18%) |
| Matched short, hard case | +18.7% | 22% | 0.89 | 1.26 | -29% | 0.64 | 0.59 | 20% | 0.14 | 55% | +9.9% | 8.9x | 1.3% | 58% | 459 | +9.7% (-10% to +30%) | +5.1% (-7% to +18%) |
| Existing long/short | +3.8% | 27% | 0.27 | 0.36 | -38% | 0.10 | -0.10 | 35% | -0.26 | 3% | +3.4% | 19.8x | 2.9% | 54% | 253 | +9.2% (-10% to +28%) | +1.9% (-13% to +16%) |

2021 to 2026:

| Account | A year | Swing | Sharpe | Sortino | Worst fall | Calmar | Beta | Tracking error | Information ratio | Invested | S&P 500 at that size | Turnover | Costs | Months up | Longest below high | Alpha a year (range) | Beyond four factors (range) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Long only | +16.9% | 33% | 0.64 | 0.92 | -44% | 0.39 | 1.15 | 26% | 0.26 | 88% | +13.1% | 8.1x | 1.2% | 53% | 942 | +4.6% (-18% to +28%) | +7.0% (-7% to +22%) |
| Index hedge | +10.7% | 29% | 0.49 | 0.71 | -46% | 0.23 | 0.82 | 26% | 0.01 | 52% | +7.5% | 10.0x | 1.4% | 51% | 1167 | +2.9% (-19% to +27%) | +5.5% (-9% to +21%) |
| Matched short | +10.7% | 29% | 0.49 | 0.71 | -46% | 0.23 | 0.82 | 26% | 0.01 | 52% | +7.5% | 10.2x | 1.4% | 50% | 1167 | +2.8% (-19% to +26%) | +5.3% (-9% to +21%) |
| Matched short, hard case | +10.7% | 29% | 0.49 | 0.71 | -46% | 0.23 | 0.82 | 26% | 0.01 | 52% | +7.5% | 10.3x | 1.4% | 51% | 1167 | +2.8% (-19% to +27%) | +5.4% (-9% to +21%) |
| Existing long/short | +10.1% | 27% | 0.49 | 0.68 | -39% | 0.26 | -0.03 | 32% | -0.02 | 2% | -1.8% | 21.2x | 2.8% | 53% | 765 | +13.8% (-7% to +34%) | +8.0% (-10% to +26%) |

- The matched account held a stock against only 4% and 7% of its buys; the fund did the rest. The two accounts are nearly one, so hypothesis 13 says little. The conditions were not loosened after the result.
- In the first run the hard case had charged the index fund the rate of a stock that is hard to borrow. Corrected; no hypothesis uses that row.
- The existing long/short account lost little or gained in every sell-off below, but made less than long only in both periods and its own worst fall was -39%.

| Period | S&P 500 | Baseline | Volatility-adjusted | Baseline at the size of: volatility-adjusted | Risk-constrained | Baseline at the size of: risk-constrained | By each stock's swings | Index hedge | Matched short | Matched short, hard case | Existing long/short |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Autumn 2018 | -19% | -29% | -21% | -22% | -25% | -24% | -22% | -24% | -25% | -25% | -6% |
| Virus 2020 | -34% | -27% | -22% | -20% | -23% | -22% | -24% | -17% | -17% | -17% | +12% |
| Bear market 2022 | -24% | -14% | -8% | -7% | -11% | -10% | -7% | -7% | -7% | -7% | +19% |
| August 2024 | -8% | -15% | -8% | -8% | -9% | -11% | -11% | -11% | -11% | -11% | -3% |
| Spring 2025 | -19% | -30% | -13% | -16% | -21% | -23% | -27% | -23% | -23% | -23% | +1% |

## 6. Where the results came from

Percent a year, before compounding. The parts add up exactly.

2017 to 2020:

| Account | Market | Sectors | Which stocks | Sizes | Shorts | Index hedge | Prices paid | Costs | Borrowing | All |
|---|---|---|---|---|---|---|---|---|---|---|
| Baseline | +16.9% | +0.1% | +9.3% | -0.4% | +0.0% | +0.0% | +0.5% | -1.2% | +0.0% | +25.2% |
| Volatility-adjusted | +10.4% | -2.2% | +5.0% | -0.2% | +0.0% | +0.0% | +0.2% | -0.9% | +0.0% | +12.3% |
| Risk-constrained | +12.9% | +0.1% | +7.8% | -0.0% | +0.0% | +0.0% | +0.2% | -1.1% | +0.0% | +19.9% |
| By each stock's swings | +14.5% | -0.3% | +7.4% | -0.7% | +0.0% | +0.0% | +0.1% | -1.0% | +0.0% | +20.0% |
| Index hedge | +16.8% | +0.2% | +9.2% | -0.5% | +0.0% | -5.0% | +0.5% | -1.3% | -0.3% | +19.6% |
| Matched short | +16.8% | +0.1% | +9.2% | -0.5% | -0.4% | -4.8% | +0.6% | -1.3% | -0.3% | +19.3% |
| Matched short, hard case | +16.8% | +0.1% | +9.2% | -0.5% | -0.1% | -4.9% | +0.5% | -1.3% | -0.3% | +19.6% |
| Existing long/short | +14.2% | -0.1% | +6.3% | +0.5% | -12.7% | +2.4% | +1.3% | -2.9% | -1.6% | +7.4% |

2021 to 2026:

| Account | Market | Sectors | Which stocks | Sizes | Shorts | Index hedge | Prices paid | Costs | Borrowing | All |
|---|---|---|---|---|---|---|---|---|---|---|
| Baseline | +18.8% | -4.7% | +6.1% | +0.4% | +0.0% | +0.0% | +1.2% | -1.2% | +0.0% | +20.5% |
| Volatility-adjusted | +9.6% | -2.9% | +2.7% | -0.2% | +0.0% | +0.0% | +0.4% | -0.7% | +0.0% | +9.0% |
| Risk-constrained | +14.7% | -3.1% | +5.0% | +1.3% | +0.0% | +0.0% | +1.1% | -1.1% | +0.0% | +17.9% |
| By each stock's swings | +15.4% | -4.3% | +4.8% | +1.5% | +0.0% | +0.0% | +0.9% | -1.0% | +0.0% | +17.2% |
| Index hedge | +18.6% | -4.7% | +5.9% | +0.4% | +0.0% | -5.5% | +1.2% | -1.4% | -0.4% | +14.1% |
| Matched short | +18.5% | -4.8% | +5.9% | +0.5% | -0.5% | -5.1% | +1.2% | -1.4% | -0.4% | +14.0% |
| Matched short, hard case | +18.5% | -4.8% | +5.9% | +0.4% | -0.1% | -5.3% | +1.2% | -1.4% | -0.4% | +14.1% |
| Existing long/short | +15.6% | -3.5% | +6.0% | -0.7% | +2.4% | -2.6% | +0.4% | -2.8% | -1.7% | +13.2% |

Most of momentum's return is the market. Choosing stocks added +9.3% and +6.1% a year. Since 2021 the sectors it stood in cost -4.7% a year.

## 7. The paper accounts before their first open (Jan 4)

| Account | Ordered | Bought | Sold short | Expected swing | Beta | Largest sector | Separate bets | S&P 500 falls 20% | Every short rises 25% | Virus 2020 again |
|---|---|---|---|---|---|---|---|---|---|---|
| Buys and shorts together | 80 | 29% | 50% | 12.4% | -0.47 | Healthcare 19% | 11 | +9.3% | -12.5% | +11.4% |
| Buys, paper candidates | 29 | 57% | 0% | 8.4% | 0.41 | Healthcare 24% | 8 | -8.2% | none | -21.0% |
| Buys, all candidates | 51 | 99% | 0% | 18.5% | 0.92 | Technology 25% | 8 | -18.3% | none | -38.1% |
| Shorts | 51 | 0% | 100% | 27.2% | -1.34 | Technology 25% | 4 | +26.9% | -25.0% | +43.7% |

The short account alone is beyond the limits for swing and beta. Together with the buys it is a bet against the market of about half its size. This describes; the accounts keep the rules they started with.

## 8. Opportunities of Dec 31, for the open of Jan 4

Each lead on the page now answers five questions apart: good setup, past evidence beyond luck, tradable on paper, suits the account, proven since written down. **For every one the second and the fifth are "no".**

| Stock | Side | Kind | Sessions | Evidence | Rank in its kind | Close Dec 31 | Wrong at | Target | Suits its account | In the account book |
|---|---|---|---|---|---|---|---|---|---|---|
| S | buy | Sector leader | 42 | Paper | 1 of 160 | $39.29 | $31.43 | $55.05 | yes | no order |
| RBRK | buy | Emerging wave | 63 | Paper | 1 of 46 | $167.97 | $134.38 | $260.92 | yes | no order |
| LSCC | buy | Pullback in a trend | 5 | Paper | 1 of 15 | $175.84 | $164.24 | $199.05 | yes | no order |
| BB | buy | Sector leader | 42 | Paper | 2 of 160 | $14.34 | $11.75 | $19.52 | yes | no order |
| UTI | buy | Emerging wave | 63 | Paper | 2 of 46 | $27.70 | $22.16 | $43.59 | yes | no order |
| CHWY | buy | Pullback in a trend | 5 | Paper | 2 of 15 | $25.51 | $23.89 | $28.74 | yes | ordered |
| FCEL | short | Strength turning | 21 | Research | 1 of 116 | $5.52 | $6.62 | $2.90 | no: the account would be expected to swing 29% a year | no order |
| CAMT | short | High-quality momentum | 63 | Research | 1 of 111 | $75.50 | $90.60 | $41.83 | no: the account would be expected to swing 27% a year | no order |
| LEGN | short | Compression to expansion | 10 | Research | 1 of 215 | $15.13 | $16.62 | $12.14 | no: the account would be expected to swing 28% a year | no order |
| VCTR | short | Trend continuing | 42 | Research | 1 of 4 | $101.64 | $111.38 | $82.17 | no: the account would be expected to swing 27% a year | ordered |
| AXTI | short | Emerging wave | 63 | Research | 1 of 136 | $30.65 | $36.78 | $2.64 | no: the account would be expected to swing 29% a year | no order |
| RH | short | Emerging wave | 10 | Research | 1 of 159 | $51.66 | $56.73 | $41.52 | no: the account would be expected to swing 28% a year | no order |

"Paper": past cases made money after costs in both periods, but not beyond luck, and since 2021 less than the average stock. "Research": not even that; every short is here. "No order" means its plan had nothing to order on Dec 31, mostly because it was first seen earlier and worked out afterwards.

## 9. Followed from now on

| | State |
|---|---|
| Three paper accounts and the journal | Go on unchanged, now safe against stops. First fills at the open of Jan 4 |
| Five frozen momentum accounts, $200,000 each | Written down for Dec 31 before the open. Their first list comes from the simulated past; all after it is forward. Nothing concluded before 60 evenings |

## 10. Tests

2,830 pass, 2 skipped, none fail. New: broken runs, outcomes of waves, ranking, versions, parts of accounts and attribution, risk, shadow accounts. The frontend builds; the new pages were opened in a browser without errors.

**An independent review of the code found eight faults before anything was live; all are corrected.** The two serious ones were in the five followed accounts: a stock that stops trading would have stopped all five for good after 60 sessions, and a split the price file learns of a day late would have stayed a false loss. Now shares are added up again from the trades every evening and a difference is written as a correction. The others: one missing session in the size of the volatility-adjusted account; records of different versions counted together on the page; the wrong sign in one stress line for shorts; a damaged log line and a stock gone from the price file could stop a page or a book; sessions worked out afterwards are now counted apart.

The whole evening program then ran on a copy of the data through four invented evenings with a split, a dividend, halted stocks, a missed night, a late one and a repeat: no fault, no needless correction, and the repeat changed nothing.

On a phone the side menu takes most of the width, as on every page of the app. That was so before and was not changed, because a redesign was ruled out.

## 11. Limits

- Both periods are used up for development. Correcting for 13 hypotheses does not correct for the phases before.
- Swings and correlations come from half a year of prices; in a crash stocks move together more than that. The line "all move together" shows it.
- Sell-offs replayed: for stocks not listed then, the fall is estimated by beta.
- Short interest is known twice a month; real borrowing fees and recalls are not known.
- Sector, beta and stock are estimates, so these parts can lend each other a little. The sum is exact.
- Costs are a model; no order was ever filled.

## 12. Commands

```
.venv/bin/python scripts/run_phase9.py accounts DATA OUT        # then capacity, hedges, waves, finish; all twice
.venv/bin/python scripts/ship_phase9.py OUT SECOND WAVES_BEFORE WAVES_AFTER 2027-01-01
.venv/bin/python scripts/build_stress.py DATA                   # once
.venv/bin/python scripts/seed_shadow.py DATA                    # once
BARSTORE_DATA_DIR=DATA .venv/bin/python scripts/precompute_board.py
```

Commits on GitHub: `3268704` (crash-safe books; rules and hypotheses), `11e986d` (waves, ranking, manifests; the study before its first run), `670fd01` (results, risk, followed accounts), `0798da1` (faults found in review).

## 13. For Phase 10

1. **Let the forward records run.** Until about 60 evenings are in, no new layer on the same past can prove anything.
2. **Matched shorts, asked properly**: more partners (neighbouring industries, baskets), written down first. It is the one open question here.
3. **Sectors of momentum**: they cost money since 2021. Momentum beyond market and industry was tried in Phase 8 and made less (20.0% and 12.8% a year), so expect little.
4. **Real borrowing costs** before any short is taken seriously.
5. Not advised: more timing rules for momentum or more uses of wave size. Six of them failed here.

# Phase 5, first version (2027-01-01)

> **Corrected on 2027-01-02.** Dollars traded, company size and ratios to price were wrong before share splits. The studies were repeated; the numbers that count now are in the result files and there. See `docs/PHASE_9_1_REPORT.md`, section 1. The text below is as it was written.

Request: `docs/research/2027-01-01-user-phase-4-1-and-5.md`, parts B, C and D. Rules, written before any result: `docs/research/2027-01-01-phase-4-1-and-5-rules.md` (changes after a result are listed at its end). Phase 4.1 passed its gate first: `docs/PHASE_4_1_REPORT.md`.
Models learn on all years before the one they predict. Results are shown for 2017 to 2020 and 2021 to 2026. Earlier phases looked at both, so agreement shows consistency, not proof. Only the forward journal is independent.

## The answer
**None of the eight hypotheses holds, and no list makes money dependably. So the system names no trade from the models.** It shows their lists of 20 buys and 20 shorts as "under observation" and follows them every evening.
- **What can be predicted:** how much a stock will move, and above all how far it may fall on the way.
- **What can hardly be predicted:** which stocks will lead. The order is right a little more often than chance, too little to pay the costs.

## 1. Factors and models
Page: **Strategies and lab → Factors and models**. Code: `src/barstore/quant/`, `scripts/run_quant.py`.

Fifteen factors in five families. Rank correlation in hundredths: 0 is chance, 100 is perfect, 3 to 5 is good in this trade.

| Hypothesis | 2017 to 2020 | 2021 to 2026 | Range, later years | Holds |
|---|---|---|---|---|
| Momentum, 63 sessions | +1.5 | +2.7 | -3.0 to +7.9 | no |
| Residual momentum, 63 | +0.4 | +0.2 | -2.9 to +3.0 | no |
| Reversal, 5 | +2.0 | +1.0 | -0.5 to +2.3 | no |
| Earnings drift, 42 | +1.5 | +1.0 | -0.1 to +2.2 | no |
| Sector leadership, 21 | +0.2 | -1.9 | -4.9 to +1.5 | no |
| Learned weights beat a plain average, 21 | -1.1 | +0.9 | -3.1 to +4.8 | no |
| Early-wave list beats the best plain rule on both sides, 21 | -0.9 points | +0.4 | -1.0 to +1.8 | no |
| Best 20 as buys and worst 20 as shorts both make money, 21 | -2.5% | -1.6% | -3.7 to +0.3 | no |

- **Closest to something:** earnings drift over 5 and 10 sessions (+1.2 and +1.0; +1.3 and +1.0) and the learned chance of leading over 5 (+2.0 and +2.4) order stocks better than chance in both periods. Neither makes money after costs. These were two of several dozen looks, without correction.
- **Shorts:** after costs, the worst 20 lost on average at every horizon and in both periods, for every score.
- **No complex model.** The rule set beforehand was a clear gain of learned weights over the plain average at two horizons. There was none at any. So no trees or neural networks were built.
- **Overlap:** momentum and residual momentum largely repeat each other (71 of 100). Reversal runs against both.
- **Waiting** one to five sessions changed little: the scores are slow, and weak from the first day.

**Separate answers**, 21 sessions, rank correlation:

| Question | 2017 to 2020 | 2021 to 2026 | Simple rule |
|---|---|---|---|
| Return against the average stock | +0.5 | +1.3 | |
| Return | +0.4 | +1.5 | |
| Will it rise | +4.8 | +6.0 | |
| Will it make a large move | +9.7 | +8.9 | +8.8, +8.2 (daily swings) |
| How far it falls on the way | +35.0 | +40.7 | +33.1, +38.9 (daily swings) |

The chances are poorly scaled. In the later years the tenth of stocks said to rise 70% of the time rose 55% of the time.
Market state, sector, dollars traded, swings and earnings reports are on the page; they were not used to choose anything. The trading persona is covered by its holding time (5 swing, 21 momentum, 63 position), not tested separately.

## 2. As an account
$200,000, 42 to 63 names a side (corrected 2027-01-01: 50 at 5 and 10 sessions, 42 at 21 and 42, 63 at 63), whole shares, at most 1% of a stock's daily trading, costs and borrowing. A year, 2017 to 2020, then 2021 to 2026:

| Score | Long and short, before costs | Long and short, after | After, hard to borrow | Buys only, after |
|---|---|---|---|---|
| Momentum, 63 | +3.1%, +12.8% | -1.4%, +7.7% | -9.2%, -0.3% | +24.7%, +13.6% |
| Residual momentum, 63 | +1.6%, +3.3% | -2.5%, -0.9% | -10.2%, -6.4% | +18.1%, +10.2% |
| Reversal, 5 | +18.2%, +6.1% | -13.4%, -19.7% | -20.1%, -25.5% | +11.4%, -1.3% |
| Earnings drift, 42 | +0.3%, -3.6% | -4.8%, -8.5% | -12.4%, -16.3% | +21.9%, +4.3% |
| Sector leadership, 21 | +4.3%, -12.2% | -3.6%, -18.7% | -10.9%, -24.2% | +9.6%, -5.8% |
| Plain average, 63 | +1.7%, +3.7% | -2.6%, -0.6% | -10.1%, -8.1% | +23.6%, +7.5% |
| Learned weights, 63 | -4.1%, -1.8% | -8.0%, -5.7% | -14.0%, -12.0% | +10.4%, +5.5% |
| S&P 500 fund | | | | +15.7%, +13.6% |
| Average stock | | | | +15.2%, +9.7% |

**No long-and-short account made money in both periods.** Momentum buys did best, and since 2021 only matched the S&P 500 fund, with a range from -5% to +44% and a deepest fall of 42%.

## 3. Wave Intelligence 3.0
Page: **Strategies and lab → Early waves**. Code: `quant/waves.py`, `scripts/run_quant_waves.py`.

Four separate steps: found, qualified, ranked, near an entry. Share of a list of 20 that made the large move:

| | Rises, 21 sessions | Falls, 21 | Rises, 63 | Falls, 63 |
|---|---|---|---|---|
| Found and qualified, to 2020 / since | 3.4% / 4.2% | 5.9% / 4.9% | 4.2% / 3.5% | 7.4% / 7.1% |
| Best plain rule, to 2020 / since | 4.3% / 4.0% | 5.6% / 4.5% | 5.8% / 3.7% | 8.0% / 6.1% |
| Chance, to 2020 / since | 2.2% / 2.5% | 3.1% / 2.3% | 2.4% / 2.8% | 4.5% / 2.8% |

- **About 19 of 20 names are still false alarms.** That is better than chance, but not dependably better than half-year return, strength against the industry or closeness to the one-year low.
- **Direction is the weak point.** Of the large moves on the 21-session rise list, 52% went up. Falls over 63 sessions did better: 65% went down.
- **Two of my steps do not pay.** For falls, ranking every stock was as good as or better than finding and qualifying first (5.6% against 4.9%). Being near an entry added nothing.
- **Lead time:** with lists of 100, 26% of the 21-session rises were listed, typically 4 sessions after their start with 63% of the move ahead. 20% of picks on the list of 20 got 20% their way before 10% against.
- **Before the wave** (on the Waves page): at 21 sessions, large falls started from stocks already weak over half a year. Large rises started from stocks with wider swings, thinner profit margins and more shares sold short than similar stocks. No fact told rises from falls in both periods at 21 sessions; at 63, strength over half a year did: falls came from weak stocks.
- No list made money after costs in both periods.

## 4. Forward test
Page: **All ideas → Ranked opportunities → Predicted**. Code: `quant/forward.py`, `scripts/precompute_quant.py`, every night.

- Before the open it writes down every stock's scores, the model versions, the lists of 20 and the full population. A list written after the open is not counted.
- Separate records for each score, holding time (5, 21, 63) and side, next to plain rules and chance. Not filled and unresolved picks are counted.
- Paper accounts for each score: equity, deepest fall, turnover, exposure.
- A list is judged from 20 finished evenings on. Until something is supported in the study, the page says there is no lead from the models.
- **Checked:** the nightly code gives the study's scores on two past evenings (at least 99% equal for every score). Four evenings run in a test copy settled only finished trades, and a repeat changed nothing.

## 5. Limits
- The later years are not independent. The first lists of 5 sessions can be judged in early February, those of 21 about a month later.
- Borrowing costs and availability are estimates.
- The facts of most stocks that left the market are missing, so factors based on reports lean on survivors.
- Two things were corrected after a first run: broken price records, and accounts that held 3 names instead of 50.

## 6. Left for later
Complex models, other factor families, intraday signals, real borrowing data, facts of departed companies (about 14,400 data calls, needs your yes), and a limit on the size of any one short.

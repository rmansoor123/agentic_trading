# RK27, RK45, RK99, RK198, RK279 — the user's leading-stock indices (2026-12-24)

**Goal (user).** Five indices of leading US-listed large caps (market cap above $5B) that beat the
S&P 500 and the S&P 100 consistently, by day, week, month and year.

**What "consistently" can mean.** If an index beats its benchmark by a steady amount with
information ratio IR (yearly excess / yearly variation of the excess), the expected share of
winning periods is about: IR 0.5 — 51% of days, 53% of weeks, 56% of months, 69% of years;
IR 1.0 — 53%, 56%, 61%, 84%; IR 2.0 — 55%, 61%, 72%, 98%. No index wins every day. The design
target is therefore a high IR, which is what makes the longer periods dependable.

## Pool
US-listed common stocks and ADRs, market cap $5B+, price $5+, median $20M+ traded a day over 63
sessions, yearly turnover at least 10% of market cap, a year of prices. One share class per
company. Caps use today's share count (no history stored); SKYD and TMS are excluded because that
count belongs to another company. Berkshire Hathaway is not in the database.

## Index
Scored at each month's last close; new weights take effect one close later. A member keeps its
seat while it ranks inside 1.5 x the index's seats. No stock above 10%. All five sizes use one recipe.

Twelve recipes, 3 x 2 x 2:
* **Score.** *momentum*: 12-1 and 6-1 month return ranks. *steady*: the same divided by the
  stock's volatility. *leader*: half steady, a quarter closeness to the 52-week high, a quarter
  earnings (mean rank of sue_yoy and beat_streak; neutral where unknown).
* **Weights.** Equal, or by market cap.
* **Sectors.** Free, or matched to the pool's sector sizes.

## Choosing and judging (fixed before any result)
* **Choose on 2008–2017 only:** the recipe with the highest IR against SPY, averaged over the
  five sizes. One recipe for all five.
* **Judge once on 2018–today.** An index passes with all of: beats SPY in >= 60% of months and
  >= 75% of calendar years (a part year counts); IR >= 0.5 against SPY and against OEF (the S&P 100
  fund); beats the whole pool weighted the same way with monthly t >= 2; worst fall no more than
  5 points deeper than SPY's. All returns include dividends.
* The pool comparison is what shows picking skill: a large-cap pool can beat or trail the S&P by
  itself. Days and weeks are reported, not required.
* Every recipe's test figures are printed for context; the choice is not revisited on them.

**Not blind.** Momentum is a published effect and earlier lab runs here covered these years for
all stocks (momentum leaders did not pass against the average stock).

Output: `scripts/run_rk_indices.py` -> `data/rk/<date>_research.json`. No API calls. Nothing goes
live in this round.

# Themes by year: who led, what came next, and what could be seen early (written before any result)

The user's observation: each year a few themes run hard. Questions: which led each year, how they did afterwards, and what marked them beforehand.

**Record.** About 50 themes (`src/barstore/themes.py`), each followed by the oldest US fund that holds it, total return, from the fund's first full year. Before a fund existed the matching industry
index may stand in; it is marked, because it is built from today's stock list and looks better than it was. Bitcoin is its own price. The list of themes is drawn up with hindsight, so the
yearly table is history; only the tests below, on real funds, say anything about method.

**Tests, real funds only, each month from 2007 with 15+ funds alive a year:** split the themes in fifths by each reading, and follow the top fifth against the average theme over the next 3 and 12 months
(and the bottom fifth, for shorts). Readings: return 12-1, 6-1 and 3 months, past calendar-like 12 months, 36 months (long-term reversal), nearness to the one-year high, place against the 200-day average, dollars traded in the
last 3 months against the year before, volatility, and fall from the three-year high. 10 readings x 2 horizons x 2 ends = 40 tests. t from Newey-West with the horizon's overlap.
**Pass:** t 3+, the same sign in both halves (to 2016, from 2017), and for the top fifth a gain, for the bottom fifth a shortfall, against SPY too.

**Launch test.** Every fund on the list: return against SPY in the first 12, 24 and 36 months after its first trade, with the t of the mean across funds.

**Stocks (second step, when company statements are loaded).** Every June and December from 2009: US stocks at $5+ and $5M+ a day. Outcome: at least doubled 12 months later; also at least halved.
Readings known that day: 6-month return top tenth; within 10% of the one-year high; doubled already in the past year; 50%+ below the high; dollars traded doubled; sales up 30%+; sales growth faster than the quarter before;
gross margin up on the year; just turned profitable; losing money; size under $2B; industry in the top fifth by 6-1 month return; and the combinations sales up 30%+ and speeding up, that plus a price within 10% of the high, and that plus a leading industry.
Reported as chance of doubling and of halving against the base rate, and the average and median return. **A sign counts as useful** if its chance of doubling is at least 1.5 times the base rate in both
halves (2009-2016, 2017-2025) and its average return beats the average stock's in at least two thirds of the snapshots.

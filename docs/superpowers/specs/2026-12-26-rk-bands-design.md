# RK Large, RK Mid, RK Small: picking on company data, written before any result

Rounds one and two picked on price and did not beat size alone. New here: every company's quarterly statements with the date they became public, and one index per size band
against the right benchmark.

| Index | Stocks | Company size, in today's money | Benchmark |
|---|---|---|---|
| RK Large 45 | 45 | $20B and up | SPY |
| RK Mid 45 | 45 | $5B to $20B | MDY |
| RK Small 99 | 99 | $1B to $5B | IWM |

- **Size limits move with the market:** each is multiplied by SPY's price then over SPY's price now. Size = price x shares in the latest public balance sheet (middle of three).
- **Pool:** US companies reporting in dollars, common stock, $5+ ($3+ for small), median daily trading of $20M / $10M / $5M (also moved with the market), yearly turnover 10%+, a year of
  prices, and four consecutive quarters of public statements, the latest under 270 days old.
- **Public when:** the filing date, or 60 days after the quarter ends if the date is missing or under 15 days after it.

## The score (one recipe, not chosen from results)

The mean of four parts, each a percentile rank inside the stock's sector and band:
- **Quality:** gross profit / assets, free cash flow / assets, return on equity. Financials: return on equity and on assets.
- **Value:** earnings / size, free cash flow / size, EBITDA / (size + net debt). Financials: earnings / size, book / size.
- **Growth:** sales growth on the year, change in net income / assets, change in gross profit / assets. Financials: the first two.
- **Momentum:** return from 12 and 6 months ago to 1 month ago.

Monthly at the last close, effective one close later. Seats split by sector size, a member stays while inside 1.5 times its sector's seats, weights by company size, none over 10%.

## Judging, 2009 to today

**Data check first:** each band's pool, weighted by size, must follow its benchmark (daily correlation 0.95+). Then an index passes if it has all of: 60%+ of months and 75%+ of years ahead of
the benchmark; information ratio 0.5+; **t 2+ against its own pool, ahead of it in both halves (to 2017, from 2018)**; worst fall no more than 5 points deeper than the benchmark's. Early years
hold fewer stocks than the real market did, which can flatter an index against the fund but not against its own pool: the pool test decides.

Reported for information only, never promoted from these results: each part alone, equal weights, and the **worst** 45/45/99 on the same score (does company data find shorts?).
A pass means a live record starts, not that it is proven.

**Added after the data check on 1,043 stocks, before any index result:** the stocks loaded first are today's most traded, so the mid and small pools held past winners (21% and 39% a year against 12.5% and
11.3%). Statements are therefore also loaded for every common stock that traded $2M+ a day for 12 months or more at any time since 2007. A pool that still beats its fund by over 3 points a year is
reported as flattered, and its index is not called a pass whatever its figures.

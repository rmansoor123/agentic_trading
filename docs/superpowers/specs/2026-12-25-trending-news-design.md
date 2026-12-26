# Trending stocks with solid news: the test, written before any result

Question: when a stock makes a large move on solid news AND was already trending that way, does it keep going?
Known already (2026-12-25 big-moves study): earnings moves alone show nothing at 1, 5 or 21 sessions; jumps with no
story fall back; drops with no story keep lagging.

Stocks: common, $5+ and $20M+ a day (20-session average) the day before. Entry at the next open, exit at the close 5, 21 or
63 sessions later. Trades on known bad prices dropped (`barstore.lab.bad_prices`).

Trend, measured the session before the move: up = above the 200-day average and up over the past 126 sessions;
down = below it and down over 126 sessions; otherwise none.

**A. Earnings, 2014-2026.** Close-to-close move of 5%+ on the session holding the reaction. Solid = reported EPS against the
estimate agrees with the move.
- A1 buy: up, beat, uptrend. A2 short: down, miss, downtrend.
- Compared with: the same news against the trend, and the same move and trend with the surprise disagreeing.

**B. Other news, 2021-2026.** Moves of 10%+ not on earnings, headline reason from `barstore.news_reason`. Solid = deal, drug,
analyst, management (both sides); also share sale and legal trouble for drops. Takeover targets excluded.
- B1 buy: up, solid, uptrend. B2 short: down, solid, downtrend.
- B3 short: up, no story. B4 short: down, no story. (Known in all stocks; here in the $20M+ ones.)

Headlines: the 6,500 sampled moves already stored, plus up to 9,000 more $20M+ moves picked at random (seed 7), 5 calls each.

**Pass** (each of A1, A2, B1-B4 at each hold; 18 tests): the lab's bar on daily means against the average eligible stock (t 3,
4 of 5 periods, up and down markets), the same sign in both halves, and a positive mean against SPY as traded, unclipped.
Fewer than 100 trades: not judged. The page shows whatever comes out, passes or not, and no rule changes after the run.

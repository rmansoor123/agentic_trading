# RK indices, round two: giants first, losers out, leaders up (2026-12-24)

Round one (momentum leaders) failed: the average large cap trailed the S&P, whose return came from
a few giants. Round two starts from those giants, so the index stays close to the S&P and its edge,
if any, is steadier.

## Better data
* Share counts by quarter from the vendor, on today's split basis, used 60 days after the quarter
  ends (middle of the last three quarters). Round one used today's count for every year.
* S&P-like pool: only companies the vendor marks as domestic (no ADRs, no Canadian primary listings). Where the vendor leaves
  that blank (424 of 2,348), a United States address counts as domestic.
* Berkshire Hathaway B added to the database; 130 stocks' misaligned split prices corrected.
Everything else about the pool is round one's.

## Index
Monthly, effective one close later, 1.5x buffer, no stock above 10%, all as in round one. A stock's
size is its market cap x (0.5 + leader rank)^p, leader rank 0-1 from round one's *leader* score. The
N largest sizes are held, weighted by size. 4 x 2 x 2 recipes:
* **Lean to leaders:** none (p 0), mild (p 1), strong (p 2), graded (RK27 2, RK45 1.75, RK99 1.5,
  RK198 1.25, RK279 1).
* **Losers:** keep all, or leave out the worst 20% on the mean rank of weak 12-1 month return, weak
  latest earnings and a recent spike large for the stock.
* **Sectors:** free, or matched to the pool's sector sizes.
The two with neither a lean nor a loser rule are the controls (simply the N largest companies) and
cannot be chosen: 14 candidates.

## Choosing and judging (fixed before any result)
* **Data check first, not performance:** the 500 largest pool companies by market cap must follow
  SPY (daily correlation >= 0.98 over 2008-2026). If not, stop and fix the data.
* **Choose on 2008-2017:** the candidate with the highest IR against SPY, mean of the five sizes.
* **Judge on 2018-today** with round one's bar: >= 60% of months and >= 75% of years ahead of SPY; IR
  >= 0.5 against SPY and OEF; monthly t >= 2 against its own control; worst fall no more than 5
  points deeper than SPY's.
* The choice is not revisited on the test figures.

**This is a second look.** Round one's results for 2018-2026 are known and shaped this design, so a
pass here means "worth a live record", not "proven". Nothing goes live in this round.

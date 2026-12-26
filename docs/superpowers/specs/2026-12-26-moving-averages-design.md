# Moving-average screens and reversals, written before any result

The user's averages: 5, 10, 20, 30, 60, 90, 180 sessions and one year (252). Questions: which moving-average setups are worth a screen, and do any of
them find reversals? The Screener shows exactly the rules tested here (`src/barstore/averages.py`), on the same stocks: common, $5+, $20M+ a day.

## Part 1: eight setups, each with its mirror short

| | Buy | Kind |
|---|---|---|
| Lined up | all eight in order, shortest on top, price above the 5-day | trend |
| Widest gap | 20-day furthest above the 180-day: top tenth of stocks (after Avramov, Kaplanski and Subrahmanyam's moving average distance) | trend |
| Dip to a rising average | 20 above 60 above 180, 20-day rising, the day's low reached the 20-day and the close held above it | continuation |
| Shakeout | 60 above 180 and rising; price closed under the 60-day within the last 5 sessions, and today closed back above it | reversal of a dip |
| Early turn | 20 sessions ago 20 < 60 < 180 (downtrend); now 5 > 10 > 20, 20-day rising, and the close went above the 60-day within the last 3 sessions | reversal |
| Big cross | the 60-day crossed above the 180-day within the last 5 sessions | late reversal |
| Snap-back | 60 above 180, price above the 180-day but 2.5+ average daily ranges (ATR 14) under the 20-day | reversal of a stretch |
| Coiled, then out | 5 sessions ago the averages from 5 to 90 lay within 4% of the price; today's close is the highest of 20 sessions and above all eight | breakout |

"Rising" = above its value 5 sessions earlier. Exits: the three plans of the trade-plan study (swing: stop 2, target 3 ATR, 10 sessions; trend: 3 ATR trailing, 63 sessions;
time: 10 sessions). 16 x 3 = 48 tests.

## Part 2: which length turns prices

For each of the eight lengths, held 10 sessions: **cross** (the close moves above the average after 20 straight closes below it; short: the reverse) and **bounce** (average
rising, 10 straight closes above, the day's low reaches it and the close holds above; short: the reverse). 32 tests.

## Judging

As in the trade-plan study: signal at the close, entry at the next open, one open trade a stock, 2014 to today, bad prices dropped, compared with the average eligible stock
over the same days. **Pass:** t 3, 4 of 5 periods, up and down markets, both halves, and a positive mean as traded and against SPY. With 80 tests, one near-pass is expected
from luck, so a passing rule must also pass t 2 with the same sign on 2003-2013, not looked at otherwise. No rule changes after the run. Every screen is shown on the page with its result.

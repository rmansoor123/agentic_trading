# Step 4: complete trade plans, buys and shorts, written before any result

Question: does a specific entry with a stop, a target and a time limit make money, on both sides?

Stocks: common, $5+ and $20M+ a day (20-session average) on the signal day, 2014 to today, trades on known bad prices dropped.
Signal at the close, entry at the next open. One open trade per stock, setup and exit plan. ATR = 14-session average true range at the signal.

| | Buy | Short (its mirror) |
|---|---|---|
| Pullback / rally | above 200-day average, 50-day above 200-day, 2-day RSI under 10 | below, 50-day below 200-day, 2-day RSI over 90 |
| Breakout / breakdown | highest close of 55 sessions on 1.5x normal volume, above 200-day | lowest close of 55 on 1.5x volume, below 200-day |
| Leader dip / laggard bounce | top fifth by 6-month return, 5 to 15% below its 20-session high, above 50-day | bottom fifth, 5 to 15% above its 20-session low, below 50-day |
| Washout / spike | down 10%+ in 5 sessions, above 200-day | up 10%+ in 5 sessions, below 200-day |

Exit plans: **swing** = stop 2 ATR, target 3 ATR, at most 10 sessions; **trend** = stop 3 ATR trailing the best close, no target, at most 63
sessions; **time** = no stop or target, 10 sessions (shows what the entry alone is worth). A bar touching stop and target counts as
the stop. A gap past the stop fills at the open. Trades without room for the full time limit before the last bar are left out.

Measured per trade: return as traded; against SPY over the same days; against the average eligible stock over the same days.

**Pass** (24 tests): the lab's bar on daily means against the average stock (t 3, 4 of 5 periods, up and down markets), the same sign in both
halves, and a positive mean both as traded and against SPY. No setup or number is changed after the run; a passing plan must then
hold on 2003-2013, which this run does not look at, before it reaches the Stock trades pages as a tested setup.

## Second question, written after the first run (0 of 24 passed) and before this one

Do the same setups work in the user's order: market, industry, stock? Same setups, exits and pass rule, with two gates known at the signal's close:
- **Market:** buys only while SPY is above its 200-day average, shorts only while it is below.
- **Industry:** buys only in the strongest fifth of industries by return from 126 to 21 sessions ago, shorts only in the weakest fifth (the ranking on the industry page).

24 more tests, so 48 in all; one or two near-passes would be expected by luck. The regime test (up and down markets) cannot be asked of a rule that trades in
one kind of market, so it is replaced by: positive in 4 of 5 periods and in both halves, t 3 or more. Anything that passes must hold on 2003-2013.

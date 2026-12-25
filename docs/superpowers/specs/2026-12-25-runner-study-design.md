# Can we spot a stock about to run? (2026-12-25)

**Question (user).** How best to spot an early trend, a trend starting now, or a stock that could
shoot up.

**The trap.** Jumpy stocks both soar and crash. A screen that finds "stocks that soared" by finding
jumpy ones is no use. Every pattern is therefore compared with stocks of the same jumpiness on the
same day (deciles of 63-session return volatility).

## Data
US common stocks, price $5+ and median $5M+ traded a day over 63 sessions as known that day, a year of
history. Signal days 2013-01-02 to the last with a full outcome. Short-interest patterns from 2018.

## Outcomes, from the next session's open
* **Run:** some close in the next 21 sessions is 20%+ above the entry. **Crash:** some close is 20%+
  below it.
* **Return** at 5, 21 and 63 sessions, clipped each day at the 1st and 99th percentiles.

## Ten patterns (fixed before any result; a repeat within 21 sessions in the same stock is ignored)
Early, before the move:
1. *Coiled near the high* — 20-day band width in the lowest 10% of its own year, within 10% of the
   52-week high.
2. *Quiet accumulation* — 50-day up-day volume at least 1.5x down-day volume, 63-day return -5% to +10%.
3. *Strength before price* — stock/SPY at a 52-week high while the price is 3%+ below its own.
Starting now:
4. *Breakout* — first 52-week closing high in 63 sessions on 2x+ usual (50-day) volume.
5. *Breakout from a coil* — the same, with band width in the lowest 20% five sessions earlier.
6. *Power gap* — opens 5%+ up on 3x+ volume and closes in the top half of the day's range.
7. *Earnings gap* — a power gap on the first session after a report that beat its estimate.
8. *Trend turn* — first close above the 200-day average in 126 sessions, 1.5x+ volume, 50-day average rising.
Could shoot up:
9. *Already running* — up 30%+ in 21 sessions, within 5% of the 52-week high.
10. *Squeeze* — 5+ days to cover (latest published short interest) and up 10%+ in 5 sessions.

## Judging
All figures are day averages (each day counts once) of pattern minus same-day, same-jumpiness stocks.
* **Spots runs:** the run rate is above peers with t >= 3, and rises by more than the crash rate does.
* **Worth buying:** the 21-session return against peers passes the lab's bar (t >= 3, 4 of 5 periods
  positive, positive in up and down markets). 5 and 63 sessions are reported.
* Also reported: average return against SPY, and the plain run rate, so the size is clear.
Ten patterns are tried; at t >= 3 fewer than one false pass is expected. Nothing goes live from this.

# Notes: which signals should make up a combined lead (brainstorm, nothing approved to build)

## What the user wants (2026-12-30)
- One lead built from many small signals: technical, fundamental, market sentiment, industry sentiment, consistency and persistence of returns, price action.
- Profitable trades, buys and shorts, tracked over the following days. Research professionals and academia thoroughly. "Keep taking notes for now."
- Their ideas: steady returns persist; reversals from moving averages (7/14/21-day above longer ones while the price is far below its 52-week high); steady EPS and cash flow growth should show in the price.
- Their concern: many tests, few profitable leads. Do not answer with single-signal test failures only.

## Proposed home (not yet confirmed)
A new page, Signals Lab, top of "4. Stock trades"; best leads to the Morning plan; results in Practice trades. Existing pages stay.

## What the trader-style leads used, and how they did
Live record 2026-08-28 to 2026-12-29, return against SPY in the trade's direction, 5 sessions. Leads overlap, so these are far fewer independent bets than the counts.

| Style | Signals | Leads scored | Avg 5-day vs SPY |
|---|---|---|---|
| Scalp / day | VWAP, opening range, relative volume, gaps, stock vs sector, lead-lag, net buying (46 fixed names) | lab only | 0 of 7 strategies passed |
| 1-3 days: oversold bounce | 3-day drop, RSI, weak close, above long average | 195 | +0.7% |
| 1-3 days: strong close | up day closing at its high, uptrend, on-balance volume | 1,453 | +0.3% |
| 3-10 days: pullback in uptrend | 3-12% dip, volume drying up, narrower range, RSI | 191 | -0.2% |
| 10-30 days: momentum continuation | 1-3 month return, trend, strength against SPY | 1,259 | +0.1% |
| 10-30 days: base breakout | tight range near the high, volume | 436 | -0.2% |
| 1-12 months: scores | 12-month momentum, ROE, margin, EPS growth, analyst rating | 5,603 | -0.2% to -1.2%; 21 days -0.8% to -4.4% |
| Tested shorts | reversal after jumps, lottery-like moves, earnings misses | ~1,500 | +1.9% to +2.7%, 61-63% beat SPY |

Common weakness: nearly all price-only, each setup used alone, no catalyst, no cash flow, no industry condition.

## Findings that change the plan
1. **Company statements are on disk.** `data/fundamentals/quarters.parquet`: 3,558 stocks, quarters since 1983, filing date known for 99%, free cash flow for 91%. The strategy
   library still marks value, quality, F-Score, accruals, asset growth and the magic formula "needs data". They can be tested, using each figure only after its filing date.
2. **The persistence test asked a different question.** It took S&P 500 stocks pushing the index one way and looked 5-10 sessions ahead. The published effect ("Frog in the Pan") is about
   6-12 months of steady small gains and the next six months. Not tested here. `trend_quality` (63-day smoothness) is the nearest, t 1.35.
3. **Unusual volume alone may point the other way here:** `volume_rising` leaned towards shorts at 10-30 days (t 2.96), against the published high-volume premium. Needs the reason (news or not).
4. Two buy signals pass (beat_streak, sue_yoy), both earnings; next are bands_tight_vs_history (t 2.7) and insider_buying_30d (t 2.6).

## Proposed signals
Status: HAVE = computed today, TEST = data on disk, COLLECT = needs history.

| Group | Signals | Status |
|---|---|---|
| Company growth and quality | EPS growth and how steady; sales growth; operating and free cash flow growth and how steady; cash-based profitability; accruals; margins; share issuance | EPS HAVE; rest TEST |
| Earnings reaction | surprise; beat streak; gap and volume on the report; days since; estimate revisions | HAVE; revisions COLLECT |
| Strength and consistency | 6- and 12-month return without the last month; steadiness of gains (up days minus down days); strength against SPY and industry; distance from 52-week high | steadiness TEST; rest HAVE |
| Price action and technical | breakout from a tight range; averages turning up (user's rule); 4%+ jump out of a quiet spell; reversal after a sharp run; lottery-like days; close in the day's range | mostly HAVE |
| Unusual activity | relative volume; news present or not; FINRA short selling; short interest; options put/call, skew, spread; insider buying | options COLLECT since 2026-12-22; rest HAVE |
| Industry | industry 1-month and 6-month strength; share of members rising; stock against industry | HAVE |
| Market mood | VIX and its curve, credit spreads, breadth, trend, macro score | HAVE; sets how many buys and shorts, does not pick stocks |
| News tone | weekly tone; the change in tone; positive or negative catalyst | HAVE, weak so far |

## Evidence
- Combining ranks gives a less noisy measure than one ranking (Stambaugh & Yuan, NBER 21533).
- All methods in Gu, Kelly & Xiu (NBER 25398) lean on momentum, liquidity and volatility; the gain comes from how signals interact.
- 153 factors fall into 13 themes and most replicate (Jensen, Kelly & Pedersen, NBER 28432).
- Steady gains: momentum 5.94% against -2.07% for jumpy gains (Da, Gurun & Warachka 2014).
- Cash-based profitability beats profit measures that include accruals (Ball et al. 2016).
- Industry momentum strongest at one month (Moskowitz & Grinblatt 1999); later work disputes that it is separate.
- Daily news tone lasts 1-2 days, weekly tone about a quarter (Heston & Sinha 2017).
- High sentiment is followed by low returns on speculative stocks (Baker & Wurgler 2006); short legs do better after it.
- Options: low put/call beats high; steep skew precedes weak returns.
- Warnings: returns 58% lower after publication (McLean & Pontiff 2016); outside the smallest stocks only 2 of 94 characteristics stayed independent after 2003 (Green, Hand & Zhang 2017).
- Practitioners: O'Neil (EPS growth, strength, near highs, 8% stop), Kullamagi (top 1-2% strength, 10%+ news gaps, his own 25-30% win rate), stocks in play (relative volume + catalyst; Zarattini et al., about 42% a year in a backtest).

## Rules proposed for the combination
- One vote a group, so near-copies do not count twice. Separate scores for buys and shorts, and for days, weeks and months.
- A signal joins only if it improves the combined result on years it was not chosen on; then the live record decides.
- Judge total profit, average win against average loss, and result against SPY, not win rate alone.

## Open questions
- Which holding period to build first?
- Is the page and its place right?

## The wave (user, evening of 2026-12-30)
"What is that wave that is driving the market at any given time": every month or two some stocks return 20-30%; spot them early and ride. Exploratory look, not a pre-registered test:
stocks at $5+ and $20M+ a day, today's industry labels, industries of 5+, 149 months since 2014, three starting days, in at the next close. Code in `docs/research/code/`.

- 4-5% of stocks gain 20%+ in a month, a median of 42 names. The five busiest industries hold 48% of them, against 32% when industry labels are shuffled: waves are real.
- Heat alone does not carry on. Stocks in the five hottest industries (5, 10 or 21 days, 70%+ of members ahead of SPY) then trail the average stock by 0.1-0.3% a month (t -0.3 to -0.8).
  Their chance of +20% rises to 5.3-5.5% from 4.3%, and -15% is likelier still (about 8%). Only 9% of hot industries are among the five hottest a month later.
- The reason matters more. Stocks that beat and jumped 5%+ in an industry where 15%+ of members (two or more) did so in 15 sessions: +0.68% a month against the average stock (t 1.7), better in both halves.
  The same strong report without company: -0.18%. In such industries, the top fifth by 6-month return: +1.9% over 63 days. Leads worth a proper test, not results: about 25 sets were looked at.
- Mirror shorts (industries with grouped misses): the stocks trailed by 0.4% a month (t -0.6).
- Now (2026-12-30): 74 of 1,775 are up 20%+ in a month, 22 of them Software - Infrastructure (security, AI software). Also strong: power producers, computer hardware, advertising technology.
  Weakest: homebuilders, specialty retail, recreational vehicles, footwear, regional banks.
- Idea to discuss: a "current wave" view naming the leading and the breaking groups, how broad and how old each is, the reason, and the stocks in it.

## Defining a wave (user: "a wave may also be a stock up 10%, you have to help define these things")
- **Stock on the move:** its return less SPY's over 10, 21 or 63 days is at least its own normal move for that many days (daily swings of the 126 days before x square root of days).
  A normal month against SPY: 11% for the middle stock, 6% regional banks, 7% electric utilities, 16% security/infrastructure software, 23% computer hardware.
- **Wave:** at least a third of an industry's stocks (three or more) on the move the same way, and twice as many as the other way.
- **Age:** starting = 10-day wave without a 63-day one; running = 21 and 63 days; tiring = 63 but no longer 21.
- Tested the same way (`wave_define.py`): about 10 groups up and 10 down on a usual day. No age predicts the next month (every |t| 1.3 or less). So the definition says where to look; the reason and the
  company's numbers must say what to trade.
- 2026-12-30: one 21-day wave up, infrastructure software (39% of 67 stocks, middle stock +9.9%). Down: homebuilders, specialty retail, recreational vehicles, footwear, regional banks (85% of 81).
- User's goal, again: trades that lead to returns; they want a path from me, not options.

## Trend grades (from the user's four rules, `docs/research/code/trend_grade.py`)
- **Needed:** close above the 200-day average, and that average higher than 21 sessions ago. Then a point each: highs climbing (three 21-session blocks); lows climbing; ahead of SPY over both 6 and 12 months; a 52-week high in the
  last 21 sessions. Strong 3-4, medium 2, weak 0-1. Downtrends are the mirror; the rest have no trend. Entry uses the shorter chart: 5-15% below the 20-day high and above the 50-day average.
- 2026-12-30, 1,825 stocks at $5+ and $20M+ a day: up 249 strong, 147 medium, 332 weak; down 208 strong, 188 medium, 319 weak; 382 none. SPY closed 0.6% below its own 200-day average.
- Since 2014 (exploratory): 78% of strong uptrends were still in an uptrend 63 sessions later, 65% of strong downtrends still down. Over those 63 sessions strong up +3.3% (level with SPY, 57% rose, average rise 13.7%, fall 10.5%);
  strong down +1.3%, 2.1 points behind SPY (t against the average stock -1.6). With SPY under its 200-day average, strong up trailed the average stock by 1.3 points.
- Use: the trend grade is the first filter, never the whole reason to trade. User is also getting strategies from another bot; turn each into exact rules and compare all on the same years.

## Trend in five windows, with company growth (`docs/research/code/trend_windows.py`)
- The user wants trend at 1, 2, 3, 6 and 12 months, not only against the 200-day average. Each window uses its own average (close above it, and rising), then a point each: highs climbing and lows climbing over the
  window's three thirds, ahead of SPY by half the stock's normal move, a window high in the last fifth. Strong 3-4, medium 2, weak 0-1; down is the mirror.
- Growing: latest quarter's profit and sales above a year ago, profit up in 3 of 4 quarters, 12-month operating cash up, known from the filing date. 614 growing and 60 shrinking of 1,826 on 2026-12-30.
- Reading the windows together: all windows up = established; 1-2 months strong but 12 not up = emerging; 6 months strong and 1 month resting = pause in a leader. Down the same way.
- Since 2014, next 63 sessions, exploratory: every up group ends within a point of SPY (growing + all windows: level, 57.6% rose, +12.8% against -9.7%). Down groups lag SPY by 0.7 to 2.3 points; shrinking +
  6 months down + bouncing lags most (-2.3, t -1.5). With SPY under its 200-day average the strong-up groups trail the average stock by 0.4 to 3.6 points. So: a ranked watchlist, with entry, exit and market rule still to be settled.
- User feedback: be proactive, run the next obvious step without asking, lead with lists they can use.

## Themes, entries and exits (`themes_now.py`, `entries_exits.py`)
- Cybersecurity was missing because the vendor files all 16 checked names under Software - Infrastructure. BUG: +29% 1 month, +68% 6 months, +113% 12 months, second strongest of 95 funds. 88% of the 16 are in a strong 6-month trend.
- Entries and exits: 150 buy and 106 short rule sets, chosen before 2021 and read after. The best early buys did not stay best (rank correlation 0.04); 13 of 150 beat SPY in both periods, the most even being growing + 6-month strong + dip that
  turns up + 21 sessions (picked after seeing both periods, t about 1 or less). Buying 50-day highs lagged SPY since 2021. No short rule set made money in both periods; 4 beat SPY in both.

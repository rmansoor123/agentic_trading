# Phase 7.1 and 8: rules, written before any result (2027-01-01)

Request: `2027-01-01-user-phase-7-1-and-8.md`. Periods: 2017 to 2020 and 2021 to 2026. **Both were examined in earlier phases**: they show consistency, not proof. What is learned is learned year by year on finished cases only. Only records written before the next open are unseen.

## Part A. Phase 7.1

| # | Fault | Rule from now on |
|---|---|---|
| 1 | A trade that crosses a doubtful price kept an exit, and the account booked it | It has no exit at all (`trade/follow.py`): no day, no price, no return. From the first doubtful day its value stands still at the last trusted close, its money and its place under the limits stay tied, and nothing is realized. A part sold before that day stays sold. The same for a record that stops without proof. Accounts refuse a trade that has an exit without a result |
| 2 | The paper account was worked out anew every evening from recent opportunities | An account book that is only added to (`trade/ledger.py`): decision (shares, limit) at a close, fill at the next open, exits, cash, holdings, realized and unrealized result, costs, equity of every session. Each evening one file, chained by fingerprints. Holdings are followed until they end, however old their opportunity is |
| 3 | A changed price file could change a written result | The written fill and exit stay. The difference is a separate correction on the evening it is found, with its reason. A result that becomes doubtful afterwards: a gain is taken back, a loss stays, both are named |
| 4 | Twenty finished evenings and a positive range made a strategy "validated" | All of the checks below |
| 5 | Board: continuing ideas showed tonight's prices as if they were the order; links to a page that does not exist; no board without the older ranking file | The first order is kept and shown next to signal price, fill and price now. Links go to Research. The board reads only its own file |

**Kinds of value**: settled (a price somebody could have had), open (marked at the last close), stale (no trade lately, last close), unresolved (no trusted price: value stands still, not counted as a result), corrected.

**Validated** needs every line, for the exact strategy, plan, size, engine and cost version:
past gain beyond luck in both periods · at least 60 finished evenings · at least 100 completed trades · at least 30 independent cases (trades of one stock count once per holding time, and evenings that overlap are divided by the overlap) · at least 6 holding times one after another · the average for each opportunity (nothing bought counts as zero) above zero with its whole range, after costs · ahead of the average stock on average · the account of the strategy above zero after costs, with a fall of at most 25% and a better return for its risk than the S&P 500 fund held at the same size · at least 95% of its ended opportunities have a result.
One line missing: it stays on paper, and the page says which. Nothing is ever promoted to real trading by the program.

## Part B. Regimes (`regime/`). Every number is fixed here; none is searched

**Market.** Five votes: S&P 500 above its 200-day average; its 50-day average higher than 21 sessions ago; up over 63 sessions; half of all stocks above their 200-day average; half above their 50-day average. First that fits:
1. stress: 21-day swing of 30% a year or more, or twice its one-year median and at least 20%
2. recovery: below the 200-day average, half of stocks above their 50-day average, and that share up 25 points in 21 sessions
3. rolling over: above it, fewer than 40% above their 50-day average, and that share down 25 points
4. range: within 4% of the average and within 4% over 63 sessions, and the path went nowhere (net move at most 15% of all daily moves added up)
5. strong bullish: five votes and 3% above the average · weak bullish: above the average with three or four votes, or five and less than 3%
6. strong bearish: no vote and 3% below · weak bearish: below the average with at most two votes
7. unclear: the rest, or a fact missing
Certainty: the share of votes on its side. **Confirmed** after five sessions in the same state, before that *forming*, and the last confirmed state is shown next to it.

**Sector and industry** (five stocks or more): average member against the average stock over 21 and 63 sessions, place among the groups, share of members above their 50-day average against 21 sessions ago. First that fits: recovery (lowest third over 63, ahead over 21, breadth rising); emerging leadership (middle third over 63, top third over 21, breadth rising); accelerating (top third over both and 21 sessions faster than the pace of 63); established (top third over 63, ahead over 21); deteriorating (top third over 63, behind over 21); emerging weakness (middle third over 63, lowest third over 21, breadth falling); lagging (lowest third over 63, behind over 21); unclear. Divergence: ahead of zero while the S&P 500 fell over 21 sessions, or the other way round.

**Stock.** Strength against the market and against its industry (63), its acceleration (21 sessions against the pace of 63), place for quiet trading, buying against selling volume, trend, one of: breakout, pullback, reversal, consolidation, trending, none clear. Wave state and catalyst as they are.

**Transitions.** *Forming* is the first session in 21 on which the signs are there; *confirmed* is when the slower sign follows within 42 sessions.
- Underperformance to strength: lowest 40% over 126 sessions, now top 30% over 21. Confirmed: top 40% over 63.
- Quiet to expansion: top fifth for quiet within five sessions, now a close beyond the 20-session extreme. Confirmed: one unit on.
- Selling to buying: volume balance in the lowest third 42 sessions ago, in the top third now, price below its 200-day average. Confirmed: above that average.
- Lost pace to recovery: top 30% over 126, was in the lowest 30% over 21 within ten sessions, now above the middle. Confirmed: a 63-session closing high.
- Weak group to emerging: the group turns to recovery or emerging leadership. Confirmed: established or accelerating.
- Market: bearish side to recovery or bullish. Too few cases for a verdict; described only.
Lead time is the sessions from forming to confirmed. Also measured: how much had happened before, how much came after, how often nothing was confirmed, and the same after confirmation.

## Part C. Hypotheses, corrected together (Holm, 16)

Held when the range is above zero in both periods and the corrected chance is under 5%. **Usable** only if, in addition, what would be bought makes money after costs in both periods. Result of an opportunity as in Phase 7: net, zero when nothing was bought, plan in use, each opportunity once.

1. Buys on underperformance turning to strength beat matched stocks over 42 sessions.
2. Buys of the strongest fifth (21 sessions) of a group that turned to recovery or emerging beat the average stock over 42.
3. Momentum buys, 63: confirmed or forming bullish market against the rest.
4. Pullback buys, 5: group established or accelerating against the rest.
5. Breakout buys, 10: quiet before (top third) and ahead of the market over 63, against the rest.
6. Emerging wave buys, 21 and 63: strength accelerating and group in recovery, emerging or accelerating, against the rest. Must hold at both.
7. Pullback buys, 5: market in a range or unclear, against the rest (mean reversion).
8. Reversal buys, 10: ahead of the market over 21 and above the 50-day average, against the rest.
9. Catalyst buys, 10: surprise and move both up and group not weak, against the rest.
10. Shorts of 21 to 63 sessions: bearish market or group weak, against the rest.
11. Waves, 42 sessions, buys: the 20 best of a day by the learned chance reach one unit before 0.75 against more often than the 20 best by the chance of a large move alone.
12. The same lists: more made for each opportunity, after costs.
13. Residual momentum account (50 names, 63 sessions) makes more than the market, size, strength and swings explain.
14. Momentum divided by swings: better return for its risk than the existing ranking.
15. Strong stocks (top 30% over 126) that are quiet (top third) beat strong stocks that are not, 21 sessions, against the average stock.
16. Choosing by conditions: each year, for each buying strategy, only market states whose finished past cases made money (200 or more); the traded opportunities make more than all of them.

Known before: the momentum account earned more on days with the S&P 500 below its 200-day average than above; breakouts gained by waiting only since 2021. Both are told here because they weigh on 3 and on track D.

## Part D. How

**Conditions.** One for each strategy, above. For information, without a claim: every strategy in every market state and group state, with number of cases, frequency, what leaving the rest out cost, and the account.
**Waves.** Cases: first session in formation of the wave of that holding time (21, 42: short wave; 63: medium). Facts: change of strength, group, quiet and volume expansion, buying volume, catalyst, a failed break taken back, market and group on its side, speed from a low start. Seven questions, each its own learned answer: a move of one unit either way; up rather than down when it comes; ignition; the furthest it goes; sessions until the target; the furthest against; target before invalidation. Learned by the two plain models of Phase 5, each year on cases finished before it. Judged by precision, recall, lists of 10 and 20, delay, what was left after detection, what went against, net result. Missed waves: moves of 1.5 units without a formation in the ten sessions before. Controls: stocks of the same day, sector and thirds of swings and beta without a formation.
**Momentum.** Accounts of 50 names over 63 sessions: as it is; only names bought in a bullish market; only from groups not weak; residual; divided by swings.
**Compression.** Alone, direction alone (strength, group, acceleration), both.
**Breakouts.** All, and those from quiet and strength: at once, delayed confirmation, retest; false ones avoided against real ones missed. 10 and 21 sessions.
**Overlap.** Ranges by blocks of months longer than the holding time; each thesis once.
**Controls of the method itself.** A planted advantage must be found, a planted disadvantage must come out negative, and conditions shuffled by day must hold in no more than about 5% of tries.
**Costs, borrowing, fills**: as in Phase 7.

## Part E. Board

Rank within comparable candidates: same side, same strategy and holding time. First by class of evidence, then by readiness, then by engine average; conditions move a rank only if their hypothesis is usable. Otherwise they are shown, with what they made in the past, and do not sort. Each lead says why it stands where it does. Nothing fills a list.

## Addendum, still before any Phase 8 result

What the parts above left open:
- **Accounts on paper**: "buy" takes only buys whose past cases made money in both periods (class paper or validated); "buy all" takes every buy candidate, to see whether the classes help; "short" takes every short candidate, as a research track of its own. $200,000 each, 2% a position, strongest first.
- **Range of a forward record**: the 95% range used for the past needs 24 months of cases. A forward record uses stretches of one holding time drawn again, widened as Student's t asks for with so few.
- **Group of a stock**: its industry when five or more members are known, otherwise its sector. *Good*: recovery, emerging leadership, accelerating, established. *Weak*: lagging, emerging weakness, deteriorating.
- **Quiet**: the width of the last 20 sessions against its half-year middle (`tight`), by place of the day. Top fifth or third for quiet means the lowest fifth or third of this width.
- **One unit** in transitions: the usual daily swing times the root of 21 sessions. Waves: times the root of the holding time.
- **Against the rest** (3 to 10): average result of an opportunity with the condition minus without it, months drawn again together in blocks longer than the holding time.
- **Matched stocks** (1): at least five others of the same day, sector and thirds of swings and beta.
- **Form of a stock**, the first that fits: breakout (short or micro wave igniting), pullback (top fifth over 126 sessions, above its 50-day average, lowest fifth over 5), reversal (lowest fifth over 63, top 40% over 21), consolidation (top third for quiet, within one daily swing times the root of 5 of its 20-day average), trending (on the same side of its 50-day average as that average moves, upper or lower 40% over 63), none clear.
- **16**: states chosen each year need 200 or more finished cases that made money on average; with fewer, everything is traded. Strategies: the seven buying ones with holding times up to 63.
- **The seven buying strategies** of 16: momentum 63, sector leader 42, pullback 5, breakout 10, emerging wave 21 and 63, reversal 10, catalyst 10.
- **Wave lists**: the 10 and 20 best among the formations that began that day (70 to 150 on a usual day). A wave counts as missed when a move of 1.5 units begins and no formation began in the ten sessions before.

## Note after the first run

- Learned waves (11, 12) are judged from 2018, not 2017: company facts start in 2017, so there was nothing to learn from before. This was forced by the data, not chosen by result.

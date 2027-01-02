# Phase 6.1 and 7: rules, written before any result (2027-01-01)

Request: `2027-01-01-user-phase-6-1-and-7.md`. Periods: 2017 to 2020 and 2021 to 2026. **Both were examined in earlier phases.** They show consistency, not proof. Only records written before the next open are independent.

## Part A. Phase 6.1

| # | Fault | Rule from now on |
|---|---|---|
| 1 | The past board left out stocks about to report, by dates nobody knew then | We have no dated record of past report schedules. The exclusion is gone from the past and from the nightly class. A scheduled report now makes an entry wait. Each evening's schedule is written down from now on, so the rule can be tested later |
| 2 | The average stock was fixed before all stocks had settled | A stock's own return and the average are two tables. The average says how many stocks it should have, how many settled, and whether it is complete. A change is a new version. An evening counts only when complete |
| 3 | A stock that stopped trading was closed at its last price | Seven endings are told apart (`trade/follow.py`). The last price counts only with proof that the company left. Otherwise: halted and still held, or no result. Days and borrowing run to the real exit |
| 4 | Net exposure could pass its limit at the fill | One stock, sector, gross, net, cash and liquidity are checked at the decision and at the fill, after costs and rounding. Breaches by prices alone are counted, and cut back from 1.25 times the limit, as far as the stock can be sold |
| 5 | Evidence of one way to trade vouched for another | Every strategy has a name made of category, side, time, entry, stop, exit, size and version. Past and forward results count only for the same name |
| 6 | One stock counted several times; missed moves only at 10 and 21 | Opportunities have a lasting number; stocks and opportunities are counted apart; missed moves at all five holding times, also against what was shown on the page; past and nightly code share one door (`trade/qualify.py`) |

## Part B. What is compared

**Opportunity.** A stock, side, category and holding time that passes `qualify.rows` with `open`: two engines for, none against, 60% of facts known, not run away, not hard to borrow, no doubtful price for 63 sessions. Seen again within 5 sessions it is the same one; after its holding time it is over. Each counts once.
**Clock.** Seen at the close of session t, over at the close of t + h, whatever the day of entry. Every plan is measured on the same opportunities.
**Result of an opportunity**: net return after costs; 0 when nothing was bought. This is the main measure. It charges an entry rule for everything it misses. The return of filled trades alone is shown, never used to compare.
**Plans** (`trade/rules.py`): 7 entries with a wide stop, 6 stops held to the end, 10 exits with a wide stop, and the plan of Phase 6. One part is changed at a time. No other numbers are tried.
**Costs**: both ways by dollars traded and swing; borrowing for the days really held.
**Order of events in a day**: unknown, so the stop comes first.

Groups: buys and shorts apart; holding times 5, 10, 21, 42, 63.
**Better** means: the difference for each opportunity against the baseline is above zero with its whole range, in both periods, after Holm correction over all plans of that side and holding time. Baselines: entries against "now"; stops against the usual stop; exits against the end of the time; whole plans against the plan of Phase 6.
**Plan used at night**: the plan of Phase 6, unless another whole plan is better in this sense. If several are, the one with the larger smaller gain. "No stop" is never used.
**Year by year**: in each year use the plan that did best, by opportunity, over all opportunities finished before that year. This shows what choosing would have brought.

## Part C. Hypotheses, corrected together (Holm, 16)

Range above zero in both periods and corrected chance under 5%, or it does not hold.

1. Buys over 42 and 63 sessions: the wide stop makes more for each opportunity than the usual stop.
2. Buys over 21 to 63: profit protection makes more than holding to the end.
3. Buys over 21 to 63: waiting for a pullback makes more than buying now.
4. Breakouts, both sides, 10 sessions: one to three sessions of confirmation make more than entering now.
5. The same: waiting until volume calms.
6. A. Momentum buys (63 sessions) beat stocks of the same sector, swings and beta on the same day, after costs.
7. A. The 50-stock momentum account with limits earns more than its market exposure explains.
8. B. After a beat and a rise that still holds five sessions later, buys beat the average stock over 42 sessions.
9. B. After a miss and a fall that still holds five sessions later, shorts do.
10. D. Waves of 21 and 42 sessions: entering at formation makes more for each wave than entering at ignition.
11. D. Leaving when the wave is exhausted makes more than holding to the end, 21 and 42 sessions.
12. E. Compression points to larger moves than a stock's own swings explain, 10 sessions.
13. E. The catalyst engine orders stocks better within 10 sessions of a report than otherwise, 10 sessions.
14. E. Strength turning orders stocks better among those already strong over half a year than among weak ones, 21 sessions.
15. E. Sector leadership orders stocks the right way over 63 sessions.
16. Momentum buys sized by swings have a better return for their risk than equal dollars.

All else is exploratory and is called so.

**Momentum account (A)**: buys only, a 21st, 42nd or 63rd renewed each day, best of the momentum family, limits on. Variants: 20, 50, 100 names; by swings; only with residual strength; only with the S&P 500 above its 200-day average; best of each sector in proportion. Explained by: the S&P 500, small minus large, strong minus weak over half a year, jumpy minus calm, all built from our own stocks. Matched stocks: same day, sector, and thirds of swings and beta, at least 5.
**Catalysts (B)**: every report with a surprise and a move. Conditions, each alone and all together: surprise and move agree; ahead of the market five sessions later; volume at least 1.5 times usual on the day; sector ahead over 63 sessions; five quiet sessions after; the move still holds after five. Decided at the close of the fifth session. Guidance: no dated record here, so it is not tested.
**Breakouts (C)**: every first close beyond the 20-session extreme on 1.5 times usual volume, qualified or not, over 10 and 21 sessions, with the six extra entries of `rules.BREAKS`.
**Waves (D)**: every first session in a state, in the upper 40% for the chance of a large move, at five holding times. Failures are in it. Share of the remaining move caught: made by the plan over the furthest it went.
**Conditions (E)**: only 12 to 15 above, and each engine alone within the category it was written for.

## Part D. Ranges and chances

Past opportunities of the same category, side and holding time, in units: how far they went for and against the trade, and how often 0.5, 1, 1.5 and 2 units came before 0.75 and 1.5 against. Split by thirds of swings where a cell has 300 cases. Learned on all years before the one judged. **Shown as a chance only if** the year-by-year forecasts beat the plain average share of all opportunities of that side and time, and miss by at most 3 points on average over tenths. Otherwise the page shows past shares and says that they are not forecasts.

## Part E. Size

Equal dollars, equal risk, by swings, by portfolio risk (`rules.SIZES`), on the same opportunities, buys and shorts in separate accounts of $200,000: one stock at most 4% (short 2%), sector 25%, gross 100%, an order at most 1% of a day's dollars, one opportunity a stock. More candidates than room: strongest engine average first. Sharpe, Sortino, fall, tail, and the share of risk in the largest sector.

## Part F. Readiness and change

States, first that fits: invalidated (stop level passed at a close, or more engines against than for); expired (time over, or the entry never came); deteriorating (engine average down 15 places in five sessions, or wave slowing, exhausted or failed); too extended (ran three daily swings in a day, or more than 2 units from its 20-session average); waiting for confirmation (the plan needs a trigger, or a report comes within two sessions); ready; approaching (within half a unit of its trigger); forming.
Change against the day it was first seen: strengthening (engine average up 10 places or more engines for), weakening (down 10, or an engine turned against it), else unchanged. The first record is never changed.

## Part G. Paper trades

Every open opportunity is written down before the next open with its strategy and all shadow plans. Each event is one line that is never changed, chained by fingerprints: seen, order, filled or not, stop moved, part sold, closed. Prices of a fill come from the daily bar after the fact, by the same follower as the studies. If a later price file would give another answer, a correction is added and the first line stays. Only the main plan uses the accounts' capital. Shadows are counted apart.

## Settled while building, before the result it concerns

- Hypothesis 4 uses the entry "delayed confirmation" (first of three sessions that closes half a daily swing further). Fixed waits of one, two and three sessions are exploratory.
- Hypothesis 6: the 50 strongest of the momentum family each day, as in the account, held 63 sessions.
- Hypothesis 8 and 9: a rise or fall is the sign of the move on the report beyond the market. It "still holds" when at least half of the move from the evening before the report is left at the close of the fifth session.
- Hypothesis 10: each wave that begins to form is bought at once, or only if and when it ignites, both until the same day. No ignition: nothing bought, zero. Both sides together.
- Hypothesis 11: waves first seen in formation, ignition or acceleration, both sides together.
- Hypothesis 12: the size of the move over 10 sessions divided by the stock's own usual swing, against the place for compression.
- Hypothesis 16: both accounts brought to the same daily swing in each period; the difference of their daily returns.
- A proven ending is settled 10 sessions after the last price, as everywhere else in the project.
- A report within two sessions changes the word on the page ("reports first"), not the paper trade: the strategy that was tested did not know about reports, and the forward test must do what was tested. The dates are kept, so that waiting can be judged later.
- Readiness of part F as it is worked out (`trade/readiness.py`), first that fits: invalidated, expired, deteriorating, too extended, reports first, approaching (the wave is forming, its 20-session extreme is not broken and at most one daily swing away), forming (further away), ready.
- Both are also measured on the past: what opportunities made by their first readiness, and what was left after five sessions by how they had changed. Exploratory.
- Shadow plans followed every evening: wide stop, trailing stop, thesis stop, no stop, profit protection, limit price, pullback, delayed confirmation, breakout. The other plans were compared only on the past.
- "Watchlist" rows are not trades and are left out.

## Changes after a result

1. **Momentum account (hypotheses 7 and 16, its variants), 2027-01-01.** The first run was wrong and is not used. An account renewed in 63 parts bought names // parts a day, at least one: 20, 50 and 100 names, and the sizing by swings, were all the same account of 63 names, so hypothesis 16 compared an account with itself (difference exactly 0). "Sectors in proportion" gave its one place a day always to the largest sector. Seen because the results were identical. The definitions above did not change; the account now does what they say (`Version.exact`). The first numbers of the account described as 50 names, really 63: 25.2% and 16.4% a year, for its exposure +10.7% [-8.0, +30.1] and +3.9% [-16.0, +24.6]. It stays in the table under its right name.
2. The label "50 names" of the phase 5.1 and forward accounts is corrected: 50 at 5 and 10 sessions, 42 at 21 and 42, 63 at 63. Their numbers do not change; the forward accounts go on unchanged.
3. **No usual swing, no opportunity, 2027-01-01.** 2,007 of 697,096 past opportunities (0.3%) were stocks listed for less than about half a year: no stop, target or size can be worked out for them, so nothing was ever bought, and they counted as zero in "made for each opportunity". Seen because the first evening showed one. They no longer qualify, in the past and at night, and every study on the kept opportunities was run again.
4. Hypotheses 1, 2, 3, 10 and 11 name several holding times. They are asked at each one, and hold only if they hold at all of them; their chance is the largest. This is stricter than pooling them, which was not tried.

# Does a higher conviction score mean a better lead? — pre-registration (2026-12-24)

**Why.** The conviction weights were set by hand on 2026-12-16 and never tested on history. The
live record is one week old. Leads are sorted by this score, so it should mean something.

**Scope.** Tested (lab) leads only: their lists can be rebuilt for 13 years with the lab's panel,
the live signal sets (weekly run 2026-12-21, frozen) and the live list rules (score_side, top 20,
3 per sector). Setup leads are not rebuilt, so this says nothing on the tested-vs-setup gap, on
the bonus or penalty for appearing on another engine's list, or on the live-record adjustment
(constant within a list). Nine lists: all stocks bucket 2 long, buckets 2, 3, 4 short; large caps
buckets 2, 3 long, 2, 3, 4 short.

**Limit.** The signals were chosen on this same history, so the lists' own returns are flattered.
The comparisons here are between names on the same list on the same date, which that does not
favour, except `strength` (it is the signal itself).

## Tests (fixed before any result)

Returns are signed for the side (a short gains when the stock falls), winsorised as in the lab,
divided by the holding period, and averaged over a side's lists each date. Longs and shorts are
judged separately. Each series is "score's favourites minus the others", same date, same list;
at least 5 names on each side of a comparison.

* **Whole score:** the top-20 list split in half by the rebuilt points (strength, kinds of data,
  insider buying, fresh report, report ahead, calm stock, liquidity). Upper minus lower half.
* **Parts**, each on the fifth of stocks with the highest list score (more names, more power):

| Part | Favourites | Others |
|---|---|---|
| strength | the top-20 list | rest of the fifth |
| data_kinds | 2+ kinds of data at the extreme decile | fewer |
| insider | an insider bought in 30 days (longs only) | none |
| fresh_report | beat (long) or miss (short) reported in the last 30 days | the rest |
| report_ahead | no report due inside the holding period | report due |
| calm | ATR 0.8% or more | below |
| liquidity | $20M+ a day | less |
| market_fit | days with SPY on the lead's side of its 50-day average | other days |

`report_ahead` uses the date the report was actually made, standing in for the calendar known then.
`market_fit` compares days, not names: a regression of the fifth's own return on the day type.

**Verdict per part and side.** The horizon for the t is the longest in that side's lists.
*Supported*: the lab's full bar (t >= 3, >= 4 of 5 periods positive, positive in up and down
markets). *Backwards*: the reverse passes that bar. Otherwise *no evidence*. market_fit is judged
on the t alone (3 or -3). Per-list figures are printed, not decided on.

**What follows.** Nothing changes in this round. A part that is backwards or has no evidence is
proposed for removal or a zero weight in a follow-up the user approves. No new weights are fitted.

Output: `scripts/run_conviction_check.py` -> `data/lab/runs/<date>_conviction_<universe>.parquet`
(daily series) and `data/lab/runs/<date>_conviction.json`. No API calls.

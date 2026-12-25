# A simpler conviction score for tested leads (2026-12-24)

**Why.** The 13-year check (DECISIONS 2026-12-24) found the score does not sort tested leads. Only
short strength was supported; the liquidity bonus was backwards for shorts; the rest had no
evidence. The user approved building a simpler score on a branch, to compare before it goes live.

## Tested (lab) leads

| Part | Now | New |
|---|---|---|
| evidence (list passed the lab, moved by its live record) | 0-30 | same: not tested, kept |
| strength | 25 x percentile | shorts: same, if the check below passes; longs: fixed at 22.5 for all |
| several kinds of data | +5 each, max 10 | shorts +3 once; longs none |
| another engine's list agrees | +5 each, max 10 | same: not tested, kept |
| insider buying, fresh report | +6, +5 | none |
| on another list the other way | -10 | same: not tested, kept |
| report due during the hold, barely moving | -5, -10 | no points; shown as a note on the card |
| fit (liquidity, stop, market trend) | 0-10 | none |

22.5 is 0.9 x 25, the middle of the top fifth, which is the group the lab tested. The scale is the
points a tested lead can reach: 30 + 25 + 10 + 3 = 68. Tiers keep their cut-offs (70, 50).

Setup and screen leads keep the current formula: none of this was tested on them.

## Check fixed before the result: does strength order names inside a short list?

The earlier check compared the top 20 with the next names, not names within the 20. Same rebuilt
lists, 13 years, pooled shorts: upper minus lower half of the top 20 by the new points
(25 x strength + 3 for 2+ kinds of data). If t >= 2 with >= 4 of 5 periods positive, short leads
are ordered by strength. If not, short strength is also fixed at 22.5 and only the +3 remains.
Strength alone is reported, not decided on. This reuses the history that suggested the change, so
a pass is a consistency check, not new proof.

## Track record

Scores before and after are not comparable. `conviction_parts` carries `version` (1 when absent);
outcomes carry it as `score_version`; the page shows the new score's record and the old one's apart.

## Result and one change made after it (2026-12-24)

The check passed: the new points order names inside the short lists, t 2.99. Strength alone did
better, t 7.30, and at least as well on every short list except all-stocks bucket 4, a tie. Names on one list differ by
about a point of strength, so a flat +3 overrides the order it was meant to nudge. The bonus is
dropped. This was decided after seeing the result, on the same history. The 68 scale stays as
fixed above; 65 is the most a lead can now reach.

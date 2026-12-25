# Which big moves are overreactions? (2026-12-25)

An overreaction is a big one-day move that later partly reverses: a jump that falls back, or a drop
that recovers. Fixed before any result was seen.

**Moves.** One-day close-to-close moves of 10%+ (part A also 5-10%), common stocks, price $5+ and
20-day dollar volume $5M+ measured the day BEFORE the move. Entry at the next open; exit at the close
1, 5 and 21 sessions after the move day. Return = the FADE (short a jump, buy a drop) minus/plus the average
eligible stock over the same days; each day's returns clipped 1/99%.

**A. Every move, 2014 onward, no headlines.** Up / down x 5-10%, 10-20%, 20%+ x on an earnings report
/ not. 12 groups x 3 holds.

**B. By reason, 2021 onward.** A random sample (seed 7) of 10%+ moves, equal jumps and drops, up to 6,500
(5 API calls each). Headlines from the previous close to midnight UTC on the move day, so all known
before the next open. Reason = first match of a fixed keyword list (`barstore/news_reason.py`):
takeover target, share sale, short-seller or legal, drug or trial, earnings, deal or contract,
analyst, management, other story, no story. Law-firm adverts, which follow drops, are ignored.

**Bar.** Pass: lab bar (t >= 3, 4 of 5 periods, up and down markets) either way (fade or follow).
Part B also needs the same sign in 2021-23 and 2024-26. t of 2 to 3 is "suggestive" and shown as such.
Groups with fewer than 100 moves are not judged. About 90 results are looked at, so one or two of
"suggestive" size are expected by luck alone.

## Follow-up checks, written AFTER the first results (so: weaker evidence)

First run: 10%+ jumps without earnings fall back; drops keep lagging; earnings moves do neither. For
some drop groups the average move recovered while the average DAY did not, which points to crowded days.
1. *Is it only jumpiness?* The same returns less stocks of the same jumpiness (deciles of the 60-session
   standard deviation before the move) instead of the average stock.
2. *Panic days.* 10%+ drops without earnings on days SPY fell 2%+, against all other days. Reported
   with raw and SPY-relative returns, because these would be bought. A pass here is a candidate to
   follow live, not a finished rule.

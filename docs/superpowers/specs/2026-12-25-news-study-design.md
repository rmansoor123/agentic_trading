# Does the reason for a move matter? (2026-12-25)

WYY tops the short list because it ran up, and it ran up on a $3.1 billion government contract. The
short signals see the move, not the reason. Two questions: should news-driven run-ups be shorted, and
do big one-day moves trade differently with and without news?

**Data.** Daily article counts per stock (`data/sentiment.parquet`), from 2020-06; signal days
2020-10-01 onwards. Lab universe ($5+, $1M+ a day), only stocks whose news was downloaded. Counts, not
the articles' content. Returns from the next open, clipped 1/99% a day.

**News-driven** (fixed before any result): over the window ending on the signal day, at least 2
articles AND at least twice the stock's usual number for a window that long (its mean over the 60
sessions before). **Quiet:** everything else. Window: 5 sessions for the run-up test, 2 for one-day moves.
Weekend articles count for the next session.

**Tests**
1. *Short list.* In the strongest fifth of the live 5-session short score, quiet names minus
   news-driven names, short return over 5 sessions. The same inside the top 20 is reported.
2. *Big moves.* One-day moves of 5%+ up or down, each split news-driven / quiet, against the average
   stock of that day over 5 and 21 sessions, in either direction (8 results).

**Bar.** The lab's: t >= 3, 4 of 5 periods, up and down markets. t of 2 to 3 is "suggestive" and may
only be shown as a note on a card. The frozen one-list rule does not change either way.
Published work points to quiet moves reversing and news moves continuing; that is the expectation.

# Phase 9.1: corrections before Phase 10 (2027-01-02)

Request: `docs/research/2027-01-02-user-phase-9-1-and-10.md`, part 1. What existed before: `docs/research/2027-01-02-phase-10-gaps.md`.

## 1. A fault in the data, found on the way

**Dollars traded, company size and ratios to price were wrong before every share split, in all studies of Phases 1 to 9.** The vendor sends old prices as they were traded, but old volume and old share counts restated for every later split. Our code multiplied the two.

- Nvidia "traded" ten times its real dollars before June 2024. A company that later joined ten shares into one "traded" a tenth.
- That is knowledge of the future: later winners looked larger, later failures smaller or too small to be looked at.
- How we know: 1,190 splits and 3,544 reverse splits show no jump in stored volume on the day.
- How much: dollars were off by more than half in 13.8% of stock-days in 2014, falling to 0.3% in 2026. Between 2% and 6% of stock-days in 2014 to 2019 were wrongly in or out of the tradable stocks, about 2% in 2020 to 2022, almost none in 2026.
- **Tonight's lists are practically untouched**, because few splits lie in the last months. The past results are what changes.

Found because the ten largest companies came out as 62% of the index in 2017. Now it is 18% in 2017 and 36% in 2026.

**Repair.** `src/barstore/lab/volume.py` is the one place that turns volume back into shares as traded. Where days are compared with each other, volume in one kind of share is used. `tests/test_volume.py` holds both.

### What it changes in the results

@@RESULTS@@

### Measured before the correction and not repeated

The numbers of these stay as they were and say so on the page "Strategy library, Evidence": the 48 wave setups and their score (Phase 3, 4.1), the matrix of conditions and the wave answers (Phase 4), the Daily Book's replay and its stress runs, the ten-name short lists, big moves over five horizons (Phase 2) and the signal lab. None of them had passed a test, so no list on the pages rests on them as proof. Repeating them is first on the list for Phase 11.

Also left: the test data picks dead companies by the same wrong dollars. Measured: 5 of about 5,300 should be added and 61 would not be needed. It changes nothing that can be seen and is repaired with the next rebuild of the test data.

## 2. The forward record holds only what was decided in time

| | Before | Now |
|---|---|---|
| Simulated momentum accounts | A missed evening was worked out afterwards and stood in the same series | It stays missed: nothing is decided, earlier orders stand, prices move on. The rebuilt series is kept apart and counts for nothing |
| Daily Book | No record of when a list was written | Time of writing is kept; days without one, or after the open, do not count. Older days are dated from the job log |
| Word "Live" for the Daily Book | Set by the program when a bar was met | "Review due: bar met". A person decides |
| A job that starts in time and ends late | Counted by its start | The clock is read again at each writing, with three minutes to spare |
| Register of opportunities | New | Written once before the open and never changed; late evenings are not written |

Times kept: data as of, decision, writing, the open it is meant for. The first evening of Dec 31 is unchanged, byte for byte. No forward trade has been filled yet; the first open is Monday, January 4.

Money is checked every evening: cash, positions, fills and results are added up again from the entries (Phase 8.1), now also with missed evenings in between.

Tests: missed evening, two missed in a row, late job, same evening twice, stop halfway and start again, prices changed later (`tests/test_shadow.py`, `test_book_live.py`, `test_broken_runs.py`, `test_registry.py`).

## 3. Evidence belongs to one exact plan

A plan has twelve parts: version, universe, direction, signal, entry, exit, holding time, size, portfolio, execution, costs, benchmark. A test counts for a plan only when all twelve are equal. Otherwise it is listed under "Tests of something similar", with the parts that differ.

- Morning plan's ten-session buys from the Daily Book score are now **untested**. The Daily Book trades 200 stocks for one day; nine parts differ.
- A stock on the board's watchlist does not get the evidence of its category: the test was made only of stocks with two engines or more agreeing and none against.
- Of 219 plans, **none is validated**. Counts: section 3 of `docs/PHASE_10_REPORT.md`.

## 4. Shorts

Shown wherever a short is named (`src/barstore/registry/shorts.py`):

- **Borrowing**: probably easy, probably hard, or unknown. It is a guess from short interest and trading; no lender is asked. Unknown is never treated as available, and such shorts are a list of their own, "to ask a broker about".
- **Four numbers, apart.** On the evening of Dec 31: 163 named, 14 probably borrowable, 0 filled in simulation, 0 held.
- **A stop is not a largest loss.** The page says so beside each short, with the fastest five-day rise of the stock and the worst past case of the strategy.
- **Extremes stay**: a single short that lost over nine times its stake in an earlier test, 551% on the practice list, 7 of 13 stress runs of the Daily Book wiped out. Checked again: all three are in the files.
- Also shown: assumed fee, share of daily trading, squeeze danger, gaps, recall risk in words, others on the same side in the sector, and the account limits (2% a stock, 25% a sector).

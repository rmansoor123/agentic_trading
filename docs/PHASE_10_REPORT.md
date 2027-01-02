# Phase 10: one register for everything the platform says (2027-01-02)

Request: `docs/research/2027-01-02-user-phase-9-1-and-10.md`. Gap assessment: `docs/research/2027-01-02-phase-10-gaps.md`. Corrections: `docs/PHASE_9_1_REPORT.md`. Rules of the studies, committed before the first result: `docs/research/2027-01-02-phase-10-rules.md`.

## The answer

- **Every opportunity now has one identity, one plan, its evidence and its history**, whichever page found it. On the evening of Dec 31: 869 opportunities in 418 stocks from 8 modules; 77 stocks named by several, 19 as buy and as short.
- **No strategy is validated.** Of 219 exact plans, @@COUNTS@@.
- **1 of 13 new hypotheses held, and it is about size, not side**: when sales growth changes pace, a large move is likelier than the stock's usual swings say.
- **The board's order does not pick better opportunities** than taking all of them.
- **The older results were too kind.** A data fault made later winners look larger. Corrected, the momentum account made 14.1% a year since 2021, not 16.9%, against 13.4% for the S&P 500.
- **One command exports everything** the platform says for an independent reader.

## 1. How it is built

Nothing finds stocks a second time. The modules work as before; the register reads what each left in the evening.

| Part | Where |
|---|---|
| The words, the twelve parts of a plan, the fields of an opportunity | `src/barstore/registry/contract.py` |
| Strategies with their own tests | `plans.py`, `evidence.py` |
| One reader a module, evidence by family | `sources.py` |
| Written once an evening before the open; changes with reasons | `store.py`, `data/opportunity/registry/` |
| Agreement and disagreement | `together.py` |
| Kinds of trader, seven qualities | `personas.py`, `quality.py` |
| Shorts, sessions, options, waves, index | `shorts.py`, `fresh.py`, `options.py`, `waves.py`, `contribution.py` |
| Looking back | `review.py` |
| Nightly step, after the board | `scripts/precompute_registry.py` (10 s) |
| Service | `/api/registry`, `/stocks`, `/evidence`, `/stamps`, `/review`, `/contribution`, `/studies`, `/opportunity/ID`, `/api/fresh` |
| Pages | All ideas: By trader, By stock, Looking back. Strategy library: Evidence. What moved the indexes: size or strength. Strategies and lab, early waves: the 13 questions. Jobs: what may be used. No new menu item |

## 2. An opportunity

Fields: identity, time, origin, classification, market, evidence, forecast, wave, plan, feasibility, ranking, risk, lifecycle, provenance. What is not known is empty, never guessed. The list of fields stands in `contract.FIELDS`.

Example, shortened:

```
id          ARQQ-buy-board.emerging.buy.10-2026-12-31
strategy    Emerging wave, 10 sessions (version 19ae6bdc4fac)
state       Ready: its entry is open
plan        next open unless it opens more than 1.5 daily swings beyond the close; 23.39, stop 18.71, target 32.86, else 10 sessions
for         strength turning; breakout from a quiet range; its industry is strengthening
against     rose hard over the last days; medium wave failing; weak market; past cases did not make money in both periods
evidence    inconclusive, 22,153 past cases that ended between -32% and +36%
forecast    side: none. Size: place 0.90 among all stocks. Expected return: not given
```

States: Discovered, Watchlist, Forming, Qualified, Waiting for trigger, Ready, Triggered, Paper eligible, Selected for paper trading, Open, Closed, Expired, Rejected, Invalidated, Unresolved. They say where an opportunity stands, never whether its strategy is any good.

## 3. A strategy and its evidence

@@CLASSES@@

"Passed", "proven" and "tested" are gone from the pages where they meant less than they said. In the strategy library "Passed our tests" is now "Signal held up, before costs".

Example: **Morning plan, high on the Daily Book's score.** Untested. Hypothesis: single stocks that rank highest rise over ten sessions. Under "something similar": the Daily Book of 200 stocks for one day, rejected; nine of twelve parts differ. Followed on paper since December 30, 2 evenings in time. Promotion: never automatic.

## 4. Where modules agree and disagree

On the evening of Dec 31, 418 stocks:

| | Stocks |
|---|---|
| Buy and short over the same time | 13 |
| Buy and short, but over different times | 6 |
| Different reasons agree | 63 |
| The same reason in several lists, counted once | 91 |
| One view only | 245 |
| Named by one module and passed over by another, with the reason | 357 |

Example: **Arqit Quantum (ARQQ)** is a buy on the board (its industry is strengthening, breakout from a quiet range) and a short in Practice trades and Ideas by style (it jumped; such jumps tend to fade). Both stand on the page; neither side has been shown to win.

## 5. Kinds of trader

| Trader | Opportunities | |
|---|---|---|
| Scalper | 0 | Abstains: no quotes or order flow |
| Day trader | 0 | Abstains: no intraday plan was ever tested; news trades come before the open |
| Growth investor | 0 | Abstains: changes of expectations are not kept |
| Momentum, swing, wave, position | 221, 544, 134, 471 | |
| Value, contrarian, event-driven | 17, 24, 50 | |
| Quantitative, long/short | 163, 786 | |

One opportunity can fit several. Each kind has its needs, what is missing, its benchmark and its rule of order in `personas.py`. Inside a list the order is: class of evidence, readiness, kinds of evidence for less those against, place in its own list, dollars traded. There is no total score. Shorts that nobody confirmed can be borrowed are a separate list.

## 6. The 13 hypotheses

Both periods had been looked at before, so this is development evidence. Corrected together (Holm). Data with the repaired volume, two equal runs.

@@HYP@@

**The first run of this study was wrong and is kept in the ledger.** It used the faulty volume, and an independent review of the code found three faults of mine: "three-month strength" was the strength of the stock's sector, filing dates that cannot be true were believed, and industries were ranked by stocks instead of by industries. All were repaired because they broke the written rules, not because of a result. The one hypothesis that holds also held in the first run.

### Ranking

Best fifth of each day, 21 sessions, after costs, against the average stock:

@@RANK@@

Random is the range of 200 blind picks. Expected net value by fifth of the order is on the page; the best fifth of buys gained +0.2% a trade since 2021 and was level with the average stock.

### Early waves

Lists of 20 a day for a close 20% away within 21 sessions, 2021 to 2026:

@@LISTS@@

Large moves can be announced, their side cannot. The lists of wild stocks lost as buys since 2021 and lost as shorts before, so neither side is a strategy. A list of 20 finds about one in twenty of all large moves.

Said beforehand against what came: the average tenth was off by about 4 points; the top tenth came out at 18% in 2024 and 34% in 2026 when 23% was said. The chance moves with the market and must not be read as exact.

### Index contribution

Contribution follows the stock's return (rank correlation 0.87) and its weight (0.59). Nothing in it, in its persistence or in its speeding up told anything beyond size, momentum and strength. The page shows the two apart and says so.

### Options

Schwab gives no history, so all starts with our first evening: 5 evenings since December 22, one missed (December 29), 530 stocks. Shown: put/call by volume and open contracts, their change, implied volatility and its change, expected move, skew, term structure. "Unusual volume" waits for 20 evenings. **No test was made.** One question is written down for after 60 evenings. Nothing is said about dealers, institutions or who started a trade.

## 7. Waves

Seven definitions are written side by side in `registry/waves.py`; none was changed. Ten forecasts are kept apart:

@@FORE@@

## 8. Looking back

Each evening, over everything written down since December 1, as if entered at the next open. All hindsight: it may give an idea for a test, never evidence.

- Ideas by style: 2,399 buys averaged -1.5% and 2,021 shorts +1.0%, in a falling month of 21 evenings. Most often wrong: the direction.
- Large moves over 21 sessions: 46, of which **29 were seen by no module**, 16 lay outside what we cover, 1 was found.
- The large gains and losses are almost all shorts in very small stocks, which may not have been borrowable.

## 9. Sessions and freshness

Every output carries the session it belongs to and one word: current, waiting, stale, incomplete, missing. A job that ended well can still be marked unusable. Found by it at once: the morning job ran on New Year's Day and showed Thursday's prices under Friday's date. Tests cover holidays, weekends, half days, late feeds, missing files and jobs that stopped halfway (`tests/test_fresh.py`).

## 10. Audit export

```
cd /Users/ranakhan/ClaudeCodeTest/Agentic_Trading
BARSTORE_DATA_DIR=./data .venv/bin/python scripts/export_audit.py
```

About 40 seconds. Writes `/Users/ranakhan/ClaudeCodeTest/audit_exports/DATE/TIME-SESSION/`, outside the public repository, sends nothing anywhere, never overwrites. `--shots` adds pictures, without the four pages that show personal lists. For a schedule, the same line can go into a job before the open, at noon and after the close.

@@EXPORT@@

Left out, and listed in its README: keys, tokens, the broker login, the user's own lists and holdings, raw prices of the vendor (only derived numbers).

## 11. Tests

@@TESTS@@

## 12. Limits

- No strategy here makes money reliably. The register makes that visible; it does not change it.
- The forward record has one evening. Until about 60, nothing can be concluded.
- The studies not repeated after the correction are listed in `docs/PHASE_9_1_REPORT.md`.
- Borrowing is guessed. A short marked "probably easy" may not be available.
- Evidence families are grouped by meaning and by how alike they were in Phases 5 and 6, not estimated anew each night.
- Scanning for "outside what we cover" uses the same price file; what the vendor lacks stays unseen.

## 13. Left for later

Repeating the remaining older studies on corrected data; real borrowing costs; history of analysts' expectations; intraday plans; the options question after 60 evenings; a schedule for the export; estimating "how much of the wave is left".

## 14. For Phase 11

1. **Let the forward record run.** The register now writes down what is needed to judge every plan on days nobody has seen.
2. **Repeat Phases 2 to 4 on corrected data**, before anything new is built on them.
3. **Look at why no module sees most large moves.** 29 of 46 were missed by all. Most likely coverage and liquidity limits, but nobody has checked.
4. **Confirm borrowing** for the shorts that are followed. Without it no short result means anything.
5. Not advised: new rankings on the same years. Thirteen more questions brought one answer, and it was about size again.

## 15. Commits

@@COMMITS@@

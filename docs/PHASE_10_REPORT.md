# Phase 10: one register for everything the platform says (2027-01-02)

Request: `docs/research/2027-01-02-user-phase-9-1-and-10.md`. Gap assessment: `docs/research/2027-01-02-phase-10-gaps.md`. Corrections: `docs/PHASE_9_1_REPORT.md`. Rules of the studies, committed before the first result: `docs/research/2027-01-02-phase-10-rules.md`.

## The answer

- **Every opportunity now has one identity, one plan, its evidence and its history**, whichever page found it. On the evening of Dec 31: 869 opportunities in 418 stocks from 8 modules; 77 stocks named by several, 19 as buy and as short.
- **No strategy is validated.** Of 219 exact plans, 21 were never tested as they are, 118 are inconclusive and 62 rejected.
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
| Service | `/api/registry`, `/stocks`, `/evidence`, `/stamps`, `/review`, `/contribution`, `/studies`, `/opportunity/ID`, `/api/freshness` |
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

| Word | Meaning | Plans |
|---|---|---|
| Descriptive | Names no trade | 14 |
| Untested | This exact plan was never tested | 21 |
| Researched | Tested, but before costs or only on companies that still trade | 4 |
| Promising | Made money after costs in both periods, beyond luck, all tries counted | 0 |
| Inconclusive | Could be luck either way | 118 |
| Rejected | Lost, or did worse than the average stock, in both periods | 62 |
| Validated | A person judged the forward record sufficient | 0 |

Followed forward: 123 on paper, 18 without orders.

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

First in each list on the evening of December 31, 2026. Examples of the format, not advice: none of these strategies is validated.

| Trader | Side | Stock | Strategy | Entry, stop, target | State | Evidence |
|---|---|---|---|---|---|---|
| Momentum trader | buy | PANW | Leaders in the leading industries, 21 sessions | 514.17, none, none | Selected for paper trading | Inconclusive |
| Momentum trader | short | NOW | Earnings drift, 5 sessions | 81.63, none, none | Discovered | Inconclusive |
| Swing trader | buy | NET | Leaders in the leading industries, 21 sessions | 410.41, none, none | Selected for paper trading | Inconclusive |
| Swing trader | short | TSN | Practice shorts, bigger names, 5 sessions | 64.20, none, none | Selected for paper trading | Inconclusive |
| Wave trader | buy | APPN | Trend continuing, long wave, 126 sessions | 58.13, 42.93, none | Ready | Inconclusive |
| Wave trader | short | HAS | Early waves, 5 sessions | 105.58, none, none | Discovered | Inconclusive |
| Position trader | buy | S | Sector leader, 42 sessions | 39.29, 31.43, 55.05 | Selected for paper trading | Inconclusive |
| Position trader | short | CRDO | High-quality momentum, 63 sessions | 87.68, 105.22, 34.03 | Ready | Inconclusive |
| Value investor | buy | S | High-quality momentum, 63 sessions | 39.29, 31.43, 58.59 | Selected for paper trading | Inconclusive |
| Value investor | short | none offered | | | | |
| Contrarian trader | buy | none offered | | | | |
| Contrarian trader | short | none offered | | | | |
| Event-driven trader | buy | GKOS | Earnings drift, 5 sessions | 273.18, none, none | Discovered | Inconclusive |
| Event-driven trader | short | none offered | | | | |
| Quantitative trader | buy | ICE | Learned chance of leading, 42 sessions | 179.72, none, none | Discovered | Inconclusive |
| Quantitative trader | short | none offered | | | | |
| Long/short trader | buy | BB | Sector leader, 42 sessions | 14.34, 11.75, 19.52 | Selected for paper trading | Inconclusive |
| Long/short trader | short | SHW | Watchlist, 63 sessions | 333.03, 369.68, 259.73 | Waiting for trigger | Untested |

One opportunity can fit several. Each kind has its needs, what is missing, its benchmark and its rule of order in `personas.py`. Inside a list the order is: class of evidence, readiness, kinds of evidence for less those against, place in its own list, dollars traded. There is no total score. Shorts that nobody confirmed can be borrowed are a separate list.

## 6. The 13 hypotheses

Both periods had been looked at before, so this is development evidence. Corrected together (Holm). Data with the repaired volume, two equal runs.

| | Question | 2017 to 2020 | 2021 to 2026 | |
|---|---|---|---|---|
| 1 | The board's order picks better buys than all eligible | -0.05% (-0.39 to +0.33) | +0.21% (-0.09 to +0.50) | did not hold |
| 2 | The board's order picks better shorts than all eligible | -0.13% (-0.35 to +0.07) | -0.06% (-0.36 to +0.22) | did not hold |
| 3 | It picks better buys than momentum does | -0.34% (-0.76 to +0.12) | +0.08% (-0.45 to +0.61) | did not hold |
| 4 | It picks better shorts than momentum does | -0.15% (-0.92 to +0.51) | -0.50% (-1.14 to +0.12) | did not hold |
| 5 | Contribution to the index tells more than size, momentum and strength | +0.000 (-0.010 to +0.010) | +0.002 (-0.011 to +0.014) | did not hold |
| 6 | Persistent contributors go on | -0.008 (-0.016 to +0.001) | -0.013 (-0.022 to -0.003) | did not hold |
| 7 | Accelerating contributors go on | -0.022 (-0.054 to +0.009) | +0.009 (-0.016 to +0.036) | did not hold |
| 8 | An industry changing places announces large moves | +0.014 (+0.005 to +0.022) | +0.004 (-0.002 to +0.010) | did not hold |
| 9 | An industry moving up announces the side | -0.035 (-0.058 to -0.014) | -0.011 (-0.033 to +0.012) | did not hold |
| 10 | Sales changing pace announce large moves | +0.063 (+0.053 to +0.072) | +0.066 (+0.054 to +0.078) | **held** |
| 11 | Sales speeding up announce the side | -0.030 (-0.058 to -0.000) | -0.033 (-0.054 to -0.013) | did not hold |
| 12 | Much news announces large moves | +0.007 (+0.001 to +0.012) | -0.024 (-0.033 to -0.014) | did not hold |
| 13 | The tone of news announces the side | -0.024 (-0.060 to +0.006) | -0.004 (-0.016 to +0.007) | did not hold |

1 to 4: difference a trade after costs. The others: rank correlation with what size, momentum, strength or swings leave unexplained.

**The first run of this study was wrong and is kept in the ledger.** It used the faulty volume, and an independent review of the code found three faults of mine: "three-month strength" was the strength of the stock's sector, filing dates that cannot be true were believed, and industries were ranked by stocks instead of by industries. All were repaired because they broke the written rules, not because of a result. The one hypothesis that holds was as clear in the first run (+0.059 and +0.066).

### Ranking

Best fifth of each day, 21 sessions, after costs, against the average stock:

| Picked by | Buys 2017 to 2020 | Buys 2021 to 2026 | Shorts 2017 to 2020 | Shorts 2021 to 2026 |
|---|---|---|---|---|
| Everything on the board | -0.26% | -0.31% | -0.66% | -0.39% |
| Random | -0.56% to -0.02% | -0.50% to -0.07% | -0.84% to -0.46% | -0.55% to -0.24% |
| The board's order | -0.31% | -0.10% | -0.79% | -0.45% |
| Momentum | +0.03% | -0.18% | -0.64% | +0.06% |
| Three-month strength | -0.17% | -0.26% | -0.75% | -0.32% |
| Calm stocks | -0.51% | -0.17% | -0.26% | -0.44% |
| Most traded | +0.09% | -0.06% | -0.40% | -0.09% |
| Wild stocks | -0.00% | -0.40% | -0.84% | -0.20% |

Random is the range of 200 blind picks. Expected net value by fifth of the order is on the page; the best fifth of buys gained +0.2% a trade since 2021 and was level with the average stock.

### Early waves

Lists of 20 a day for a close 20% away within 21 sessions, 2021 to 2026:

| Built from | Right (any stock: 16%) | Went up first | As buys, after costs | As shorts | Found of all large moves |
|---|---|---|---|---|---|
| swings | 63% | 47% | -2.9% | +2.2% | 4.9% |
| swings, momentum, strength | 67% | 48% | -1.6% | +1.0% | 5.2% |
| with compression | 54% | 51% | +0.0% | -0.6% | 4.2% |
| with industry, sales, news | 53% | 51% | -0.3% | -0.3% | 4.1% |

Large moves can be announced, their side cannot. The lists of wild stocks lost as buys since 2021 and lost as shorts before, so neither side is a strategy. A list of 20 finds about one in twenty of all large moves.

Said beforehand against what came: the average tenth was off by about 4 points; the top tenth came out at 18% in 2024 and 34% in 2026 when 23% was said. The chance moves with the market and must not be read as exact.

### Index contribution

Contribution follows the stock's return (rank correlation 0.87) and its weight (0.59). Nothing in it, in its persistence or in its speeding up told anything beyond size, momentum and strength. The page shows the two apart and says so.

### Options

Schwab gives no history, so all starts with our first evening: 5 evenings since December 22, two missed (December 23 and 29), 530 stocks. Shown: put/call by volume and open contracts, their change, implied volatility and its change, expected move, skew, term structure. "Unusual volume" waits for 20 evenings. **No test was made.** One question is written down for after 60 evenings. Nothing is said about dealers, institutions or who started a trade.

## 7. Waves

Seven definitions are written side by side in `registry/waves.py`; none was changed. Ten forecasts are kept apart:

| Forecast | State | |
|---|---|---|
| Chance of a large move, either way | supported | The one forecast that held in both periods. It follows the stock's usual swings closely and says nothing about the side. |
| Chance to rise | experimental | Shown on the predicted lists. Right about as often as a coin. |
| Chance to fall | experimental | The other side of the chance to rise, with the same weakness. |
| Chance that a forming wave breaks out | supported | Breakouts are found more often than by chance. Buying them did not beat the average stock. |
| Size of the expected move | supported | From the stock's own swings; shown as its usual move over the holding time. |
| How much of the wave is left | not available | Only the spread of how past cases at the same stage ended is shown. It is not a forecast for the stock. |
| How long it will last | not available | Never tested as a forecast. Holding times are fixed by the strategies, not estimated. |
| How far it may go against the trade | experimental | The worst day by day of past cases, and the stock's own worst of a year. Gaps can be larger. |
| Chance that it goes on | not available | Being in a later stage was tested as a reason to buy; no setup beat the average stock dependably in both periods. |
| Chance that it ends | not available | Leaving a wave when it looked exhausted was tested against holding on and did not help in both periods. |

## 8. Looking back

Each evening, over everything written down since December 1, as if entered at the next open. All hindsight: it may give an idea for a test, never evidence.

- Ideas by style: 2,399 buys averaged -1.5% and 2,021 shorts +1.0%, in a falling month of 21 evenings. Most often wrong: the direction.
- Large moves over 21 sessions: 46, of which **29 were seen by no module**, 16 lay outside what we cover, 1 was found.
- The large gains and losses are almost all shorts in very small stocks, which may not have been borrowable.

## 9. Sessions and freshness

Every output carries the session it belongs to and one word: current, waiting, stale, incomplete, missing. A job that ended well can still be marked unusable. Found by it at once: the morning job ran on New Year's Day and showed Thursday's prices under Friday's date. Tests cover holidays, weekends, half days, late feeds, missing files and jobs that stopped halfway (`tests/test_fresh.py`).

## 10. Audit export

```
cd Agentic_Trading
BARSTORE_DATA_DIR=./data .venv/bin/python scripts/export_audit.py
```

About 30 seconds. Writes `../audit_exports/DATE/TIME-SESSION/`, outside the public repository, sends nothing anywhere, never overwrites. `--shots` adds pictures, without the four pages that show personal lists. For a schedule, the same line can go into a job before the open, at noon and after the close.

Sample of January 2, 2027: 65 of 65 pages and tabs captured, none failed, 869 opportunities, 33 MB. Start with its `README.md` and `platform_summary.md`. The manifest lists what was expected, what was captured, the code version and a fingerprint of every file.

Left out, and listed in its README: keys, tokens, the broker login, the user's own lists and holdings, raw prices of the vendor (only derived numbers).

## 11. Tests

2,917 tests pass, 2 are skipped; the page build has no type errors. New: register, evidence, freshness, volume before splits, audit export, missed evenings and late jobs, short risk, looking back. An independent review of the code found eight faults; all are repaired and most have a test.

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

- `58f07fa` Request of phase 9.1 and 10
- `184a26d` Phase 9.1: missed evenings stay missed in the simulated accounts, one register of strategies and opportunities, short-sale risk, session-aware freshness
- `7dca06d` Register served to the pages, a look back at earlier leads, freshness of every output
- `861dde1` Audit export of every page and tab
- `eb7fefa` Phase 10 rules of the small studies, before any result
- `6fc4560` Volume and shares as traded before splits; register pages, index size against strength, phase 10 runner
- `067edb8` Review of phase 10: own evidence only where the tested conditions hold, clock read at each writing, volume compared in one kind of share, study inputs corrected
- `3574667` Results of phases 1 and 5 to 7 with corrected volume; one meaning for every word of evidence; reports
- `609fca2` Phase 9.1 and 10: corrected results of phases 8 and 9, results of phase 10, reports, decisions and ledger

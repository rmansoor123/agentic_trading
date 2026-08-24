# Horizon-Keyed Scoring Platform — Design Spec

**Date:** 2026-08-23
**Status:** In progress — core axes decided, several items deliberately open (see *Open questions*)
**Supersedes:** `2026-08-23-dual-model-scoring-design.md` (its defect analysis and scoring
math carry over; its trend/reversion model split does not — that split turned out to be a
horizon artifact).

**Goal:** Produce daily leads across explicit holding horizons, let the user hand symbols
back for deep analysis, and accumulate forward evidence about which signals actually work —
without a backtest.

---

## Part 1 — Decided

### Three axes

The system is organized on three independent axes. Keeping them separate is the core design
decision; collapsing any two produces the defects catalogued in the superseded spec.

| Axis | What it is | Role |
|---|---|---|
| **Horizon** | How long the position is held | *Measurement* — decides which forward return judges the signal |
| **Style** | Which risks the trade carries | *Risk* — decides whether a trade suits the user today |
| **Regime** | Market state at issue | *Conditioning* — decides when a bucket works |

A lead is the triple **(bucket, style, regime-at-issue)**.

### Horizon buckets

Defined in **trading days**, half-open intervals so no name lands in two buckets. Calendar
equivalents are display-only (ratio ≈ 0.69).

| # | Label | Trading days | Calendar | Engine |
|---|---|---|---|---|
| 0 | **Scalp** | intraday | minutes–hours | intraday feed |
| 1 | **Day trade** | intraday, flat at close | 1 session | intraday feed |
| 2 | **Overnight** | `[1, 2)` | 1–3 d | daily bars |
| 3 | **Micro-swing** | `[2, 7)` | 3–10 d | daily bars |
| 4 | **Swing** | `[7, 21)` | 10–30 d | daily bars |
| 5 | **Position** | `[21, 63)` | 30–90 d | daily bars |
| 6 | **Extended position** | `[63, 126)` | 90 d – 6 mo | daily bars |
| 7 | **Investment** | `[126, ∞)` | 6 mo+ | daily bars |

Buckets 0–1 are served by the existing intraday engine (sub-project 10), not by the daily
scoring engine. Six buckets on daily bars, two on intraday: **two engines, one taxonomy.**

Labels differ from the user's working names on one point: "swing" is placed at 10–30 calendar
days rather than 1–3, matching industry usage, and 1–3 days is called "overnight" after the
risk that defines it.

### Measurement grid

**1, 5, 21, 63, 126, 252 trading days** — the standard quant grid (21 ≈ 1 month, 63 ≈ 1
quarter, 126 ≈ 6 months, 252 ≈ 1 year). Results are directly comparable to published
research; an ad-hoc grid would not be.

**Every lead is stamped at every grid point, regardless of which bucket issued it.** This is
the single highest-value, lowest-cost decision in the spec: it measures each factor's full
decay curve live, so the data — not the literature, and not this document — eventually
determines which horizon each factor belongs to.

### Style tags

Style is not a relabelling of horizon. It is defined by **which risks the trade carries**,
which makes it computable per lead rather than decorative.

| Style | Overnight gap | Weekend | Earnings | Typical stop |
|---|---|---|---|---|
| Scalp | no | no | no | fraction of ATR |
| Day | no | no | no | ~0.5 ATR |
| Overnight | yes | sometimes | avoided | 1–1.5 ATR |
| Swing | yes | yes | usually avoided | 1.5–2.5 ATR |
| Position | yes | yes | yes | 2–4 ATR |
| Investment | yes | yes | yes, repeatedly | thesis-based |

### Market regime

Computed from `BarStore` — no new data required — and stamped on every lead at issue:

- SPY above / below its 200-DMA (trend state)
- Realized-volatility percentile (vol state)
- Share of the universe above its own 50-DMA (breadth)
- Cross-sector dispersion (rotation state)

This is what lets the ledger later answer *"does the Position bucket work only in low-vol
uptrends?"* — a question no single axis can answer alone.

### Universe gate

Applied before any factor is computed. **Corrected from the superseded spec**, which used
`require_sector: true` and would have silently dropped 1,126 legitimate common stocks.

| Rule | Default |
|---|---|
| `type == 'common'` | required |
| `min_market_cap` | `300_000_000` |
| `min_dollar_volume` | `5_000_000` |
| `min_price` | `5` |

Measured on the current table: `type` cleanly separates 3,539 common from 2,381 ETFs (all
ETFs lack a sector; 1,126 common stocks also lack one). After the floors, **1,910 names
survive, 1,909 of which have a sector** — so sector data is effectively complete on the gated
set, but `type` is the semantically correct gate and does not depend on that holding.

Sector is therefore a *data-availability* concern for neutralization only, never a gate.

### Scoring math

Carried over from the superseded spec, unchanged:

1. **Rank-normalize every factor** to `[-1, 1]` (average ranks for ties; `n <= 1` → 0).
   Outlier-immune by construction — this replaces raw z-scores that reached |75|.
2. **Sector-neutral** ranking for value and quality categories; global-rank fallback when
   sector is missing or the sector has fewer than `min_sector_size` (default 10) members.
3. **Category score** = mean of present signed factors.
4. **Composite** = `Σ(w_c × cat_c) / Σ(w_c for categories WITH DATA)` — dividing by *present*
   weight, so missing data is handled explicitly in confidence rather than silently shrinking
   the score.

**One engine, N model specs.** `MODEL_SPECS` is keyed by horizon bucket; `score_universe`
runs once per bucket. Adding or retuning a bucket is data, not code.

### Factor orientation by bucket (seeded from literature, to be overridden by evidence)

The same factor legitimately changes sign across horizons — this is why the earlier
trend-vs-reversion split dissolved into the horizon axis.

| Bucket | Primary drivers |
|---|---|
| 2–3 (1–10 d) | Short-term **reversal**, oversold, gaps, volume spikes. Momentum inverted. Fundamentals irrelevant. |
| 4 (10–30 d) | Reversal fading, early momentum emerging, relative strength. |
| 5 (30–90 d) | **Momentum** proper, analyst revisions, trend template. |
| 6 (90 d–6 mo) | Momentum plus quality and profitability. |
| 7 (6 mo+) | **Value and quality** dominate; momentum decays out. |

Supporting findings: short-term reversal (Jegadeesh 1990, Lehmann 1990); 12-1 momentum with
1–6 month holds (Jegadeesh & Titman 1993); post-earnings drift over ~60 trading days;
long-horizon reversal at 3–5 years (De Bondt & Thaler).

These are **priors, not conclusions.** Once the ledger has forward data, measured IC-by-horizon
replaces them.

### Earnings

Three distinct rules, decided separately:

| Rule | Decision |
|---|---|
| Use earnings-derived **factors** (`eps_growth`, `analyst_upside`, `eps_est_next_year`) | **Keep** |
| Hold **through** an announcement | Avoid — **deferred**, see below |
| Trade the **event itself** (straddles, surprise bets) | No |

Using past earnings *information* is not the same as carrying earnings *risk*.

**Deferred, with a known blocker:** `securities.parquet` has no announcement date and nothing
in the codebase references one, so the avoidance rule is currently unimplementable. It needs
an earnings-calendar ingest (EODHD has an endpoint; it would mirror the existing weekly
fundamentals refresh). Not being built now.

A structural limit applies regardless: companies report every ~63 trading days, so avoidance
is feasible for buckets ≤ 4, partial for bucket 5, and **impossible for buckets 6–7**, where
the honest treatment is to flag proximity rather than pretend to filter.

### Evidence ledger — how "what works" gets answered

No backtest required. The machinery largely exists and is wired to the old ensemble report:
`paper/journal.py`, `paper/record.py`, `paper/outcome.py` (`OutcomeEvaluator`, forward return
vs SPY with a `worked` flag, horizon hardcoded to 5), `paper/livescorecard.py`.

What this spec adds:

1. **Journal every lead with its full factor snapshot** — every factor value, bucket score,
   confidence terms, style tag, regime state, and **ATR at entry**. Append-only, immutable.
2. **Multi-horizon forward returns** — extend `OutcomeEvaluator` from one hardcoded horizon to
   the full grid, stamped as bars arrive.
3. **Rolling IC per factor, per bucket, per horizon** from the accumulating ledger.
4. **Calibrate confidence against it**, once there is enough data.

Recording ATR at entry is what makes a later move to volatility-scaled buckets possible —
bucketing by expected ATRs of movement rather than calendar days, so a 1% mover and an 8%
mover stop sharing a bucket.

### Honesty constraints

- **Evidence accrues at wildly different rates.** Bucket 3 yields ~35 independent periods a
  year; bucket 7 yields about two. Score all buckets; put an evidence bar in front of only
  three or four for a long while, and **say so in the UI** rather than implying equal support.
- **Cross-sectional observations are not independent.** 25 leads on one day is nowhere near 25
  observations. Statistical power comes from distinct periods, not names.
- **Confidence is not a probability** until it has been calibrated against realized outcomes.
- **Realistic factor ICs are 0.02–0.05.** Per Grinold, `IR ≈ IC × √Breadth` — returns come
  from many small edges, not few certain ones. A system built to surface "high conviction"
  from factor scores will mostly surface outliers, which is exactly what the current one does.

---

## Part 2 — Open questions (resume here)

1. **Confidence design.** Deliberately unresolved. The superseded spec proposed a geometric
   mean of agreement × breadth × coverage × diversification. Standing recommendation: ship the
   *construction* fixes, hold off on a second hand-built formula, and derive confidence from
   the ledger once forward data exists. Not yet agreed.
2. **Which buckets to build first.** Asked, not answered. Recommendation: bucket 5 (30–90 d)
   first — strongest published evidence, existing factors already suit it, validates in months
   rather than years.
3. **Sequencing** — evidence ledger before scoring rebuild, after, or together. Recommendation:
   ledger first, since forward data is the bottleneck and the clock starts the day it ships.
4. **Rebalance and exit rules per bucket.** Barely discussed. Holding period is an *output* of
   rebalance frequency and turnover, not an input; each bucket needs a defined exit (time,
   stop/target, or signal-decay).
5. **Per-bucket factor sets and category weights.** Priors above need review before coding.
6. **Earnings-calendar ingest.** Deferred by decision.
7. **Analyze page** — per-symbol panel showing all bucket scores, contributions, decile
   positions, and eventually how similar setups performed in the ledger. Agreed follow-up.

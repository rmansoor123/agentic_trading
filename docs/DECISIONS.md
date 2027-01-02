# Model decision log

Every change to what the system believes — a threshold, a factor, a weight, a gate —
with the evidence behind it and the date it was measured. Append-only: superseded
entries are marked, not deleted, so a reversal is visible rather than silent.

**Why this file exists.** Thresholds accumulate. Six months from now the only way to
know whether `volume_dryup <= 0.60` is a measured value or something someone guessed
is a record like this one. An entry with no evidence line is a guess, and should say so.

**How to read an entry.** `Evidence` is what was measured and how. `Verdict` is what the
evidence supports — including "nothing", which is a common and useful outcome. `Change`
is what was actually done, which is sometimes less than the evidence would allow.

**Reproduce any of it:**

```bash
BARSTORE_DATA_DIR=./data .venv/bin/python scripts/calibrate_setups.py 5    # in-sample sweeps
BARSTORE_DATA_DIR=./data .venv/bin/python scripts/validate_setups.py 5     # purged walk-forward
BARSTORE_DATA_DIR=./data .venv/bin/python scripts/evaluate_factors.py 5    # IC / decay / redundancy
```

---

## Standing methodology rules

Applied to every decision below.

1. **Out-of-sample or it does not count.** A threshold chosen on the data it is judged
   on is fitted, not calibrated. Purged walk-forward, with the purge sized to the label
   horizon and an embargo on top — forward returns overlap, so adjacent windows leak.
2. **Fold-to-fold threshold consistency is the stability test.** A gate whose optimum is
   0.60 in all five folds is a parameter; one that flips between 1.10 and 0.50 is a
   regime artifact. The neighbour-shape measure proved unreliable near zero.
3. **Winsorise before averaging anything.** R-multiples and forward returns are violently
   fat-tailed. This has been re-learned three times: raw z-scores reaching |75| in the
   original composite, a baseline expectancy of +2.7R in the calibration harness, and a
   quintile mean of +3875% in the factor harness.
4. **Rank, do not z-score.** Outlier immunity by construction.
5. **Record negative results.** A gate measured to add nothing is a finding, and it stays
   in this file and on the glossary page.
9. **A train/test split inside ONE market period is not sufficient.** Prefer a longer
   sample over a cleaner split — on 2026-09-05 two results that passed a midpoint
   split were reversed by widening the window from 6 months to 2 years.
8. **Never judge an exit rule on a sample with many open trades.** The closure rate
   is itself a function of the parameter being swept — a wider stop resolves fewer
   trades, and the survivors are the fast winners.
7. **No regime-conditional behaviour without a walk-forward split.** The derived
   table must agree across folds AND beat the fixed orientation out of sample. On
   2026-08-30 all four candidate factors had stable tables and three still failed.
6. **`n_dates`, not `n`.** 1,900 names on one date is closer to one observation than to
   1,900.

---

## 2026-08-24 — Threshold calibration (in-sample sweep)

**Evidence:** `scripts/calibrate_setups.py`, 5 years, ~1,055 dates, 1.85M ticker-days.
Expectancy in R-multiples, entering at the NEXT open (never the signal-day close).

| gate | measured | verdict |
|---|---|---|
| `volume_dryup` | monotonic: 0.90 → +0.044R, 0.60 → +0.071R | tighten |
| `range_contraction` | 0.95 → +0.030R (below the +0.038R baseline), 0.70 → +0.058R | tighten |
| bucket-3 `rsi` | flat +0.038 → +0.040 across 35–70 | **no edge** |
| bucket-2 `ret_3d` | monotonic: −0.12 → +0.083R | tighten |
| bucket-2 `rsi` | monotonic: ≤25 → +0.067R | tighten |
| bucket-2 `clv` | flat across its whole range | **no edge** |
| bucket-4 `pct_52w` | every level scored BELOW the +0.163R baseline | **contradicted** |

**Change:** applied the tightenings; widened bucket-3 `rsi` so it stops excluding names
for no reason; left bucket-4 thresholds alone rather than fit them to one regime.

**Caveat, recorded at the time:** in-sample. Superseded by the walk-forward below.

---

## 2026-08-24 — Purged walk-forward validation

**Evidence:** `scripts/validate_setups.py`, 5 expanding folds, purge sized to the label
horizon + 5-day embargo. Only out-of-sample scores counted.

| gate | folds chose | OOS mean | verdict |
|---|---|---|---|
| `volume_dryup` | **0.60 ×5** | +0.086R, positive 5/5 | **VALIDATED** |
| bucket-2 `rsi` | **25 ×5** | +0.089R, positive 4/5 | **VALIDATED** |
| bucket-2 `ret_3d` | −0.12 … −0.03 | +0.073R | mixed |
| `range_contraction` | 1.10, 1.10, 0.50, 0.50, 0.50 | +0.252R | **UNSTABLE — regime artifact** |
| bucket-3 `rsi` | 70, 35, 35, 40, 40 (spread 35) | +0.040R = baseline | **NO EDGE** |
| bucket-4 `pct_52w` | 0.50 ×3, 0.70 ×2 | +0.158R | **prefers the OPPOSITE of the gate** |

**Change:** `volume_dryup` 0.65 → **0.60**; bucket-2 `rsi` 30 → **25**. Everything else
left in place with the finding recorded.

**Note on `range_contraction`:** its high OOS mean comes from the later folds being
favourable, not from the gate working. Kept at 0.70 as a middle value, flagged
regime-dependent.

---

## 2026-08-30 — Factor evaluation (IC, decay, redundancy)

**Evidence:** `scripts/evaluate_factors.py`, 1,245 dates, 2.19M ticker-days. IC computed
per date (never pooled) as a rank correlation against forward return.

**Headline: every factor tested has |IC| ≤ 0.023 and ICIR ≈ 0.1.** Reference points are
0.02–0.05 for IC and ~0.5 for a respectable ICIR. On this universe and window the factor
library is weak — these are 0.01-level effects, and none is close to overcoming costs.

| factor | IC@1d | IC@5d | IC@21d | IC@63d | note |
|---|---|---|---|---|---|
| `atr_pct` | −0.0231 | −0.0213 | −0.0193 | −0.0112 | strongest and most consistent; low-vol anomaly |
| `pullback_20d` | +0.0124 | +0.0043 | +0.0070 | +0.0015 | |
| `pct_52w` | +0.0119 | +0.0104 | +0.0085 | +0.0030 | decays fast — a SHORT-horizon factor |
| `ret_1d/2d/3d` | ~−0.003 | ~−0.010 | ~−0.008 | ~−0.004 | short-term reversal, peaks at 5d |
| `volume_dryup` | +0.0007 | +0.0036 | +0.0062 | +0.0022 | best ICIR (0.11), tiny IC |
| `range_contraction` | +0.0009 | +0.0024 | +0.0045 | +0.0001 | monotone quintiles (0.90) |

**Quantile monotonicity:** `ret_1d/2d/3d` at −0.90 (clean reversal), `rsi` +0.90,
`range_contraction` +0.90. These are the factors whose quintiles step cleanly rather
than depending on one tail.

**Redundancy** (average cross-sectional rank correlation; no pair reached the 0.8
duplicate threshold):

```
pct_52w ↔ ma_cross          0.77     both measure "how far up is this name"
rsi ↔ ret_10d               0.77
rsi ↔ pullback_20d          0.74
ret_2d ↔ ret_3d             0.77
range_contraction ↔ volume_dryup  0.56
```

**Verdicts:**
1. Short-term reversal (bucket 2) is **confirmed** — negative IC peaking at 5 days with
   monotone quintiles.
2. `atr_pct` is the strongest factor in the library and is **used only for sizing**. A
   signal computed and discarded.
3. `pct_52w` **is** predictive, but at 1–5 days, not the 10–30 days bucket 4 uses it at.
   This partly rehabilitates `base_breakout`'s gate while relocating it.
4. `pct_52w` and `ma_cross` at 0.77 are effectively one factor, and bucket 5 weights both.

**Change:** see the 2026-08-30 entry below.

---

## 2026-08-30 — Acting on the factor evidence

**Change 1 — add low volatility as alpha (buckets 5–7).**
`atr_pct` has the largest and most consistent |IC| in the library (−0.023, stable across
all four horizons) and was used only to size trades. Added as a `low_volatility` category
with orientation −1 (lower ATR ranks better).

**Change 2 — stop double-weighting position (bucket 5).**
`pct_52w` and `ma_cross` correlate 0.77 and both sat in bucket 5's `trend` category,
equal-weighted, so the same "how far up is this name" signal counted twice. `ma_cross`
removed from bucket 5; `pct_52w` retained as the one with measurably better IC.

**Change 3 — relocate `pct_52w` to where its information lives.**
IC decays from +0.0119 at 1 day to +0.0030 at 63. It is a short-horizon factor.
`base_breakout` (bucket 4, 10–30 days) leaned on it as a hard gate at 0.85 — which the
walk-forward had already contradicted. The gate is loosened toward what the folds chose
rather than removed, since it is what makes the setup a breakout at all.

**Not done, deliberately:** no factor weights were fitted to IC. Estimated ICs are noisy
and fitting weights to them is a fast route to overfitting; equal weight within a
category remains the default until there is out-of-sample evidence for anything else.

---

## 2026-08-30 — Neutralization and regime conditioning

Two questions the raw IC table could not answer: are the factors weak or merely
contaminated by sector/size exposure, and does a factor with ~zero average IC actually
work in one regime and fail in another?

**Evidence:** `scripts/evaluate_factors_neutral.py`, 1,245 dates, 2.19M rows. Sector
demeaned then log-market-cap regressed out, per date. Regimes from the benchmark's
trailing 200-day MA and expanding-median realised vol — both computed only from data
available at that date, guarded by a test that truncating the series cannot change
earlier labels.

### Question 1 — does neutralization help? NO.

| | at 5d | at 21d |
|---|---|---|
| factors whose \|IC\| improved | 5 of 12 | 3 of 12 |
| factors whose \|IC\| worsened | 7 of 12 | 9 of 12 |

The clearest case is `atr_pct`, the strongest factor in the library: raw IC −0.0193 at
21 days, neutralized **+0.0049** — it loses almost all its magnitude and flips sign.

**Verdict:** the low-volatility effect this system was picking up is largely a
SECTOR AND SIZE effect, not a stock-specific one. Neutralizing removes the exposure and
the signal with it. The same holds for the short-horizon reversal factors, whose IC
roughly halves.

**Change: none.** Factors stay raw. Neutralization is the textbook step and it was worth
measuring, but on this universe it destroys more signal than it cleans. Recorded so
nobody re-derives it from first principles and applies it blind.

**Caveat:** this says the factors' information is concentrated in sector/size tilts. That
is a real finding about the signals, and it also means composite leads carry unintended
macro exposure. It argues for portfolio-level exposure control rather than
factor-level neutralization.

### Question 2 — is any factor regime-dependent? STRONGLY YES.

Neutralized IC at 21 days, split by market regime (595 up/low days, 400 up/high, 246
down/high):

| factor | down/high | up/high | up/low | spread |
|---|---|---|---|---|
| `atr_pct` | **+0.0307** | −0.0246 | +0.0123 | 0.0553 |
| `pct_52w` | **−0.0303** | −0.0048 | +0.0192 | 0.0495 |
| `pullback_20d` | **−0.0335** | +0.0126 | −0.0039 | 0.0461 |
| `ma_cross` | −0.0153 | −0.0083 | +0.0166 | 0.0320 |
| `ret_5d` | −0.0176 | +0.0111 | −0.0030 | 0.0287 |
| `volume_dryup` | +0.0196 | +0.0056 | −0.0046 | 0.0242 |

**Every factor's regime spread exceeds its average IC, most by several times.** These are
not weak signals — they are CONDITIONAL signals whose conditions we have never used.

Specific findings:

* **`atr_pct` flips sign with the market.** In falling volatile markets high-ATR names
  outperform (+0.031); in rising volatile markets they underperform (−0.025). Adding it
  unconditionally as `low_volatility` on 2026-08-30 was therefore wrong on average — it
  is right only in up markets.
* **`pct_52w` reverses completely.** +0.0192 in calm uptrends, −0.0303 in falling
  volatile markets. This finally explains the bucket-4 walk-forward failure: the test
  window mixed regimes, so a genuinely conditional factor averaged to nothing.
* **`pullback_20d` is the most regime-sensitive** (spread 0.046). Buying pullbacks works
  in rising markets and is actively harmful in falling volatile ones — exactly what a
  trader would expect, and exactly what an unconditional model cannot express.
* **`volume_dryup`, the one OOS-validated gate, is the most stable** — positive in both
  down/high and up/high. That it survived walk-forward while others did not now has an
  explanation.

**Change: none yet.** Acting on this means adding regime as an input to the models — a
design change, not a threshold tweak. Recorded first; the next session decides the shape.

**Note on `down/low`:** only 4 trading days in five years, so no IC is estimable there.
Any regime scheme must handle that state without pretending to knowledge.

---

## 2026-08-30 — Regime-conditional factor orientation (SHIPPED)

**Change:** factor orientation is now a function of market regime rather than a constant.
`src/barstore/scoring/regime_specs.py` holds the table; `leads.py` resolves it per run.

**Evidence:** the regime IC measurements in the entry above.

| factor | down/high | up/high | up/low | measured IC |
|---|---|---|---|---|
| `atr_pct` | +1 | −1 | +1 | +0.0307 / −0.0246 / +0.0123 |
| `pct_52w` | −1 | −1 | +1 | −0.0303 / −0.0048 / +0.0192 |
| `pullback_20d` | −1 | +1 | −1 | −0.0335 / +0.0126 / −0.0039 |
| `ma_cross` | −1 | −1 | +1 | −0.0153 / −0.0083 / +0.0166 |

**Three rules constrain it**, so this does not become curve-fitting:

1. A factor only flips where the measured IC difference reaches `MIN_FLIP_IC = 0.02` —
   the size of an entire ordinary equity factor. Smaller differences are noise.
2. Unmeasured or unknown regimes **fall back to the base orientation**, so behaviour is
   unchanged where there is no evidence. `down/low` (4 trading days in five years) is
   deliberately not modelled.
3. Orientation is +1 or −1 only. A 0 would silently drop the factor and change the
   composite's denominator; suppression is a separate decision for the setup layer.

**Effect, verified on 2026-08-28 data (regime `up/low`):** buckets 5–7 median lead ATR
moved from 2.66–3.02% to 4.72–5.16%. The `atr_pct` flip reversed the selection, which is
what the evidence said should happen — and confirms that adding `low_volatility`
unconditionally earlier the same day was wrong on average.

Every lead now carries its regime, and the rationale states which flips were applied.

**NOT yet done:** regime-gating the SETUPS. `pullback_in_uptrend` has IC −0.034 in
down/high, so buying pullbacks there is actively harmful and the setup should probably
not publish in that regime at all. That is a suppression decision, separate from
orientation, and is the obvious next step.

**Caveat, stated plainly:** this is an in-sample fit. The regime ICs were measured on the
same five years the table now encodes. It should be walk-forward validated — measure
regime ICs on a training window, apply them to the test window — before being trusted.

---

## 2026-08-30 — Walk-forward validation of the regime table (MOSTLY REVERSED)

**Evidence:** `scripts/validate_regimes.py`, 4 expanding folds, 21-day purge + 5-day
embargo. Per fold: derive an orientation table from the TRAIN window only, apply it to
the TEST window, and compare against the fixed base orientation.

| factor | fixed \\|IC\\| | regime \\|IC\\| | better in | table stable? | verdict |
|---|---|---|---|---|---|
| `ma_cross` | 0.0077 | **0.0283** | 3/4 | yes | **VALIDATED** |
| `atr_pct` | 0.0272 | 0.0209 | **0/4** | yes | **FAILED** |
| `pullback_20d` | 0.0160 | 0.0163 | 1/4 | yes | **FAILED** |
| `pct_52w` | 0.0084 | 0.0114 | 1/4 | yes | **FAILED** |

**The important detail:** the folds were internally consistent — every fold derived the
same table — but that table DISAGREED WITH THE FULL-SAMPLE FIT on sign:

```
                 walk-forward derived      shipped (in-sample)
atr_pct          up/low  -1                up/low  +1
pct_52w          up/high +1                up/high -1
pullback_20d     up/low  +1                up/low  -1
ma_cross         up/high +1, up/low -1     up/high -1, up/low +1
```

So the in-sample fit had three of four factors backwards. The regime ICs measured over
five years were real; they simply did not persist out of sample.

**Change:** `REGIME_ORIENTATION` reduced to `ma_cross` only, with the walk-forward
signs. `atr_pct`, `pct_52w` and `pullback_20d` revert to fixed base orientation, and
buckets 5–7 return to selecting lower-volatility names (median lead ATR back to
2.66–3.02% from 4.72–5.16%).

**What this cost and what it bought.** Two changes shipped earlier the same day are now
known to have been wrong: adding `low_volatility` unconditionally, then flipping it by
regime. Both were made on in-sample evidence and both were caught by the same
validation discipline within hours. That is the process working, but it is also a
reminder that in-sample regime structure is easy to find, intuitively compelling, and
mostly spurious — the flips felt obviously right ("high-vol outperforms in a selloff")
and three of four were not real.

**Standing rule added:** no regime-conditional behaviour ships without a walk-forward
split, and the derived table must agree across folds AND beat the fixed orientation
out of sample. Agreement alone is not enough — all four factors had stable tables and
three still failed.

---

## 2026-08-30 — Evidence ledger (SHIPPED)

**What.** `src/barstore/ledger.py` plus `scripts/update_ledger.py`, wired into the
nightly after `precompute_leads`. Every published lead is journaled the day it is
published — before its outcome exists — and outcomes are stamped as bars arrive.

**Why it is different from a backtest.** It cannot be overfitted. A backtest chooses
what to test after seeing the data; the journal is append-only and written first.

**Two evaluation methods, both recorded:**

* **Horizon return** — enter next open, exit N bars later, at every point of the grid
  (1/3/5/10/21/63) regardless of which bucket issued the lead. This lets the data say
  where a signal actually works rather than assuming the horizon we filed it under.
* **Trade simulation** — enter next open, exit on stop, target, or horizon, whichever
  comes first. This is what the lead TOLD you to do, and its R-multiple is the number a
  desk would quote. A lead can have a positive horizon return and still be a loss
  because it was stopped out on day 2. Reporting only the first would flatter the system.

**Conservative choices, made deliberately:**

* A bar whose range spans BOTH stop and target is recorded as a **stop**. Daily bars
  cannot say which came first, and assuming the target would flatter every result.
* A stop already breached at the entry bar's **open** is recorded as `gap_through_stop`
  at the open, not as a clean stop fill at its stated price — the trade never existed at
  that level.
* Still-running trades are `open` with a null R-multiple, never zero. Zero-filling would
  drag every aggregate toward zero as the ledger grows, and hit rate would be computed
  over unfinished bets.
* Journaling is idempotent on `(as_of, ticker, bucket, setup)`, so a nightly that runs
  twice cannot double-count.

**Provenance.** Each row records the git SHA that produced it. Without that, "the setup
stopped working" and "we changed the setup" are indistinguishable in hindsight — and
this system has changed its thresholds four times in a week.

**Status: 116 leads journaled, 0 outcomes.** Leads are `as_of 2026-08-28` and bars end
the same day, so there are no forward bars yet — correctly reported as zero rather than
invented. The first closed trades appear within days; bucket-level expectancy needs
weeks, and the 63-day horizon needs a quarter.

**This is the first thing in the system that can measure whether leads make money.**
Everything before it measured how leads were constructed.

---

## 2026-09-05 — First ledger evidence: bucket 2 stops are too tight (DIAGNOSED, NOT FIXED)

**Evidence:** `scripts/update_ledger.py` over 6 journaled dates (672 leads, 61 closed),
then `scripts/investigate_stops.py`.

**The finding.** Bucket 2 is the only bucket with a meaningful closed sample and it is
losing:

```
bkt  closed  open  hit%  avgW  avgL     expR   totR  stop  targ
  2      35    49   23%  1.76  0.93   -0.312  -10.9    25     8
```

Three measurements, taken together, say the direction is right and the trade STRUCTURE
is wrong:

1. **Stops sit inside daily noise.** Median stop distance 2.88% of price against a
   median ATR of 3.48% — a stop of **1.00 ATR at the median, and 66% of stops sit
   INSIDE one ATR**. Ordinary single-day movement reaches them.
2. **Stops are hit in a median of ONE bar**, targets in two. Trades are dying before the
   thesis has time to work.
3. **Forward returns are positive.** Bucket 2's 3-day return is +0.85%, the best of any
   bucket. The names go the right way; the trades do not survive to see it.

**Maximum adverse excursion is the cleanest number:**

```
eventual winners (4):  median MAE 0.63 ATR, 75th percentile 0.66
eventual losers (15):  median MAE 1.40 ATR, 75th percentile 1.70
```

Winners and losers separate on MAE, which means a stop between them has real
information — but the winner sample is 4 trades and cannot carry a decision.

**Change: NONE.** The obvious move — widen the stop — is not supported by what the
sweep actually shows. Expectancy appeared to rise monotonically with stop width, to
+0.426R at 3 ATR. That is an artifact:

```
stop (ATR)   closed   still open   of 121
      0.50       73           48      121
      1.00       44           77      121
      2.00       15          106      121
      3.00       11          110      121
```

A wider stop does not only avoid losses, it stops trades RESOLVING. At 3 ATR only 11 of
121 have closed, and what closes early is dominated by trades that hit their target
fast. Expectancy rose by SELECTION, not by skill — the unresolved losers are simply not
counted yet.

**What would settle it:** re-run the sweep once most trades have closed (a few weeks at
this horizon), or evaluate on historical leads where every trade has resolved. Until
then this is a well-supported hypothesis with a measurement that cannot yet test it.

**Standing rule added:** never judge a stop or exit rule on a sample where a large
share of trades are still open. The closure rate is itself a function of the parameter
being swept.

---

## 2026-09-05 — Stop width on RESOLVED trades (bucket 4 CHANGED, bucket 2 refuted)

**Evidence:** `scripts/backfill_leads.py` replayed the current setup logic across 12
dates (Jan–Jun 2026, 10 trading days apart), each with ≥63 bars of runway — **618 leads,
99–100% of which resolve at every stop width**. `scripts/sweep_stops.py` then swept.

**Why this measurement and not the live ledger's.** The live sweep showed expectancy
rising monotonically to +0.426R at 3 ATR, but the closed count collapsed from 73 to 11:
a wider stop does not only avoid losses, it stops trades RESOLVING, and what closes
early is dominated by fast target-hits. Here closure is 99–100% at every width, so the
comparison is finally like-for-like.

### Bucket 2 — hypothesis REFUTED

```
 ATR    hit%   avgW   avgL     expR
0.50     21%   3.07   0.95   -0.108
1.00     35%   1.88   0.98   +0.018    <- current
1.50     45%   1.27   0.99   +0.021
2.50     58%   0.78   0.99   +0.026    <- "best", +0.008R better
3.00     61%   0.65   0.99   +0.005
```

Widening buys +0.008R per trade. That is noise. Hit rate climbs 35%→58% while average
win falls 1.88R→0.78R and the two effects cancel — the classic stop trade-off. **The
current 1.0 ATR is already near-optimal and total expectancy is ~zero at every width.**
Bucket 2's problem is not its stop; it is that the setup has no edge to protect.

This also corrects the live-ledger reading: 1.0 ATR showed −0.338R there against +0.018R
here. Same parameter, different sample — the live figure was distorted by unresolved
trades, exactly as the closure caveat predicted.

**Change: none.**

### Bucket 4 — real, and VALIDATED out of sample

```
 ATR    hit%   avgW   avgL     expR     train    test
1.00     19%   3.90   0.97   -0.030    -0.024  -0.036
1.50     29%   2.86   0.98   +0.143    +0.145  +0.141   <- taken
2.00     39%   2.05   0.97   +0.198    +0.282  +0.113
2.50     45%   1.58   0.94   +0.197    +0.293  +0.099   <- train optimum, overfits
3.00     48%   1.30   0.93   +0.151    +0.202  +0.099
```

Split at the midpoint: train Jan–Mar, test Mar–Jun. **Every width from 1.5 to 3.0 beat
1.0 out of sample.** The train optimum (2.50) loses two thirds of its edge in test
(+0.293 → +0.099), which is what overfitting looks like. 1.50 has near-identical train
and test expectancy (+0.145 / +0.141), which is what a real parameter looks like.

**Change: `min_risk_atr` 0.8 → 1.5 for `momentum_continuation` and `base_breakout`.**
Out-of-sample improvement +0.136R per trade against the current setting.

**Caveat on scope.** The backfill replays CURRENT setup logic on past data, so it cannot
validate the setups themselves — their thresholds were calibrated on overlapping
history. It IS valid for stop width, because the stop is applied after a lead exists:
"given these entries, which exit would have done better" does not depend on how the
entries were chosen.

**A memory bug worth recording:** the first backfill re-sliced a 34M-row frame per date
and reached 16 GB resident and climbing. Pre-slicing per ticker once fixed it. Any
future point-in-time replay should slice once and reuse.

---

## 2026-09-05 (later) — Wider backfill REVERSES the morning's stop-width change

**Evidence:** `scripts/backfill_leads.py` widened from 12 dates to **50 dates
(Jul 2024 – Jun 2026)**, giving **2,458 resolved leads** — 1,153 in bucket 4, 100%
closure at every stop width.

### Stop width: the morning's finding does not hold

| ATR | expR (50 dates, 1,153 leads) | expR (12 dates, 293 leads) |
|---|---|---|
| 0.75 | +0.195 | +0.043 |
| **1.00** | **+0.207 (best)** | −0.030 |
| 1.50 | +0.200 | +0.143 ← changed to this |
| 2.00 | +0.178 | +0.198 |
| 3.00 | +0.145 | +0.151 |

The curve is **flat from 0.75 to 2.5** — every value lands between +0.18 and +0.21R.
Stop width barely matters for this setup. The 6-month sample said 1.00 ATR was
*negative* and 1.50 clearly better; on 2 years, 1.00 is the best value and 1.50 is
within noise of it.

**Change: `min_risk_atr` reverted 1.5 → 0.8.**

This is the second time in one day that a result which passed a train/test split was
overturned by a wider sample. The morning's split was real — train +0.145, test +0.141
— but both halves came from the same six months. **A held-out split within one market
period is not a substitute for a longer sample.**

### Parameter sweep: nothing stable, and the reason is instructive

`scripts/sweep_params.py` swept `min_rr`, `max_reward_atr` and the target multiple with
a midpoint split. Every parameter showed an identical train/test gap of ~0.18R:

```
                 train expR   test expR    gap
min_rr 1.5          +0.036      +0.217    0.181
max_reward 4.5      +0.036      +0.217    0.181
target mult 1.0     +0.036      +0.217    0.181
```

That is not a parameter effect. The test period (Mar 2025 – Jun 2026) was simply a much
better market for this setup than the train period, and every value inherits the same
gap. **No changes made.**

Two things the sweep did establish:

* `min_rr` above 1.5 collapses the sample (556 → 41 leads) for no gain. The floor is
  correctly placed.
* Targets projected further out scored better in both windows (1.5× → train +0.094,
  test +0.348), which is worth a separate investigation — but the regime gap makes it
  untrustworthy from this measurement.

### The number that matters

**Bucket 4 expectancy is +0.207R on 1,153 resolved leads over 2 years, at the current
configuration.** That is the strongest evidence this system has produced, and it says
the edge lives in the SETUP rather than in its construction parameters — which are flat
and therefore have nothing to overfit.

**Standing rule added:** a train/test split inside one market period is not sufficient.
Prefer a longer sample over a cleaner split; both of today's reversals came from
splitting a short window rather than lengthening it.

---

## 2026-09-08 — IC on the 19 new professional metrics, and a factor withdrawn

`scripts/evaluate_factors.py 5` over a 2,167,371 ticker-day panel, 1,245 dates.
Reference bands: real equity factor IC is 0.02–0.05, ICIR ≈ 0.5.

### Getting the measurement to run at all

The professional metrics are computed one ticker at a time from the tail of its
history, which is right for the nightly and far too slow across years of
cross-sections. `calibration.add_professional` reimplements 19 of the 23 as grouped
rolling operations. Two implementations of one definition is the arrangement that has
silently drifted here four times, so they are pinned together by
`tests/test_panel_matches_pointwise.py`, which fails if a panel factor is added without
a pointwise counterpart. Building it immediately caught two:

* `bollinger_width` is defined on the POPULATION stdev; the vectorised version used the
  sample default — a clean 2.6% bias at n=20.
* `vol_percentile` and `squeeze_percentile` used `rank(pct=True)`, which returns
  `(count_below + 1) / n` and therefore can never return 0. "The tightest it has ever
  been" was unreachable by construction.

Four metrics have no panel form and were not measured: `higher_high_count` needs swing
detection (a loop, not a roll), `max_drawdown` needs a rolling peak within each window,
and `turnover`/`shares_change` need `shares_outstanding`, which has no history here.

### What carries information

| factor | best IC | horizon | ICIR | hit% | quintile mono |
|---|---|---|---|---|---|
| `amihud` | +0.0358 | 63d | 0.34 | 64% | 0.90 |
| `dist_52w_low` | +0.0252 | 63d | 0.22 | 59% | 0.90 |
| `vol_percentile` | −0.0157 | 63d | −0.25 | 62% | −0.30 |
| `bollinger_width` | −0.0170 | 21d | −0.11 | 55% | 1.00 |
| `ma_slope` | +0.0141 | 63d | 0.13 | 57% | −0.10 |
| `chaikin_money_flow` | +0.0134 | 1d | 0.15 | 56% | 1.00 |

**No edge** (ICIR below 0.11, not worth a gate): `trend_slope`, `money_flow_index`,
`up_down_volume_ratio`, `squeeze_percentile`. `beta` scores ICIR −0.03 and that is the
expected result — it is a risk measure, not a return factor, and it is kept for sizing.

### amihud: withdrawn

`amihud` was the best factor this project had measured — top IC, monotone quintiles, a
10.2% top-quintile 63-day return (winsorised), and no correlation above 0.45 with
anything in the redundancy table.

It is **−0.947 rank-correlated with log(dollar_volume)**, which was never a candidate
factor because the harness only scored price-derived panel columns.

```
amihud (raw)                     +0.0358   ICIR  0.34   64%
log(dollar_volume) alone         -0.0403   ICIR -0.49   65%
amihud, liquidity-neutralised    -0.0023   ICIR -0.02   46%   <- gone
amihud, most-liquid half only    -0.0201   ICIR -0.23   54%   <- sign flips
```

Amihud adds nothing over dollar volume; its entire IC is the illiquidity premium, and
plain `dollar_volume` measures it better. **Not promoted to any horizon.**

**The finding that replaces it:** `log(dollar_volume)` has **ICIR −0.49**, at the
reference standard and stronger than anything previously measured in this system. It is
already stored in `UNIVERSAL_METRICS` and had simply never been evaluated as a factor.
Its strength concentrates in the thinner half of the universe — inside the most-liquid
half the effect inverts, which bounds where it is usable.

### A result thrown away for lookahead

A first neutralisation used `market_cap` and reported size-neutralised amihud at IC
0.1686, ICIR 1.44, 93% hit. That is impossible for equities and it was a bug in the
test, not a discovery: `market_cap` is a static point-in-time field, so ranking 2021 by
2026's market cap is direct lookahead — a name is large today because it already rose.
`log(dollar_volume)`, computed from each date's own bar, is the correct control.

**Standing rule added:** a control variable must be point-in-time. Any static field
joined on ticker (market cap, sector, shares outstanding) carries the present into the
past and will manufacture an IC that cannot be traded.

### Redundancy already in the library

* `dist_52w_high` is rank-correlated **1.00** with `drawdown_from_high` — the same
  number stored under two names.
* `plus_di` / `minus_di` / `di_spread` are 0.83–0.91 correlated with plain `rsi`. The
  DI family is RSI wearing a trend label.
* `atr_pct` / `realized_vol` 0.91; `ma_cross` / `ma_slope` 0.85; `pct_52w` /
  `drawdown_from_high` 0.90.

Not removed pending a decision — recorded so the composite is not accidentally counting
one signal several times.

### Contradicted: rank correlation vs mean quintile return

`bollinger_width` has a NEGATIVE IC (−0.0170) and a POSITIVE, perfectly monotone
quintile spread (+1.25, mono 1.00) at the same horizon, after winsorising. The two
disagree because they ask different questions: the rank correlation says most wide-band
names slightly underperform, the quintile mean says the ones that win, win big. The
volatility family (`atr_pct`, `realized_vol`, `downside_vol`, `bollinger_width`, all
mutually 0.63–0.91) has a lottery-shaped payoff, so ranking on it is not the same trade
as sizing on it.

### Reproduce

```
BARSTORE_DATA_DIR=./data .venv/bin/python scripts/evaluate_factors.py 5
BARSTORE_DATA_DIR=./data .venv/bin/python -m pytest tests/test_panel_matches_pointwise.py
```

---

## 2026-09-08 — market-holiday rows were setting `as_of`

2026-09-07 was Labor Day. The vendor still printed 47 rows: sub-penny prints, five with
zero volume, and WILC at $8,252 against a real price near $5. Twelve thousand names
print on a normal session.

Those 47 rows moved `bars["date"].max()` onto a closed day, and that maximum is where
`precompute_metrics` took its `as_of` — so the metrics table, every lead built from it
and every research report were stamped with a date the market never opened, while
carrying Friday's prices.

`barstore/sessions.py` decides by COVERAGE rather than a holiday calendar: a session is
a date on which a meaningful fraction of the universe printed. That needs no extra
vendor feed, survives half-days (which have full breadth), and catches an outage or a
truncated download as readily as a holiday — all of which produce the identical defect.

The reference must be LOCAL. A first version compared every date to the present-day
universe and flagged 12,403 non-sessions, because this store starts in 1962 when a few
hundred tickers existed against twelve thousand today. A centred 21-day rolling median
asks the only question that matters: did this date print like the dates around it?

Result: **349 non-sessions across 1962–2026, every one a US market holiday**, all under
0.5% coverage against a 25% threshold — two orders of magnitude of separation, so the
exact line does not matter. 1,079 junk rows of 34,589,281.

**Correction to the 2026-09-07 audit:** it recorded the benchmark as three days stale.
That was wrong. The benchmark was correct and current; `bars` was contaminated.

---

## 2026-09-08 — two silent-null defects, and the Lead Cohort Report

Both defects were found by trying to answer one question: how does the strongest lead
compare to GOOG and AMZN? Neither would have surfaced from a per-ticker page.

### The strongest lead did not exist

FAF's research showed `[FAIL] adx None >= 20.0` on a setup marked MATCHED. Four links:

1. `adx()` built an object-dtype Series via `.replace(0, pd.NA)`, so the following
   `.ewm()` raised `DataError: No numeric types to aggregate`. `metrics.compute`
   catches failures, so ADX was stored as **NaN for 388 of 1,887 names (20.6%)**. It
   did not compute a weak value — it crashed.
2. `float(nan)` is not `None`, so the `if None in (tt, rs, macd, adx, ...)` guard
   passed it through.
3. `nan < 20.0` is **False**, so a reject-if-below-threshold gate cannot reject NaN.
4. `max(0.0, min(1.0, nan))` is **1.0**, so the missing input scored MAXIMUM strength.

All five leads with a perfect 1.000 strength had NaN ADX; every lead with real data
scored lower. True values: FAF 12.99, SBRA 10.05, XMTR 13.62 — all below the gate of
20. VEON (35.0) survived with strength 1.000 → 0.593.

Fixed at three `pd.NA` sites (adx, stochastic, and sessions.py written the same day),
plus a NaN-safe `base.metric()` accessor and a `SetupMatch` guard that RAISES on a
non-finite strength rather than clamping it to 1.0. ADX nulls 388 → 0.

**Standing rule added:** a gate must be written so that a missing input FAILS it. A
reject-if-below comparison cannot do that, because every comparison against NaN is
False. `micro_swing` was already correct by accident — its checks are
`not (min <= v <= max)`, which does reject NaN.

### Delisted tickers were producing leads

The universe gate takes each ticker's last 20 bars regardless of WHEN they occurred, so
a name that stopped trading still shows 20 bars of healthy volume. Five sat in the
universe and two produced leads: CMII (last bar 2022-02-18, 1,659 days stale) and EMIS
(2021-02-12, 2,030 days). CMII carried a 3-month return of **+27,542%** from a reverse
split that was never adjusted, with no corporate action recorded for it.
`delistings.parquet` holds 2 KB and does not catch them.

Now gated on recency (`_MAX_STALE_DAYS = 10`): 203 tickers excluded, universe 1,887 →
1,877, both leads gone.

### Consequence for the bucket-4 evidence

`leads._context()` builds indicators from `row.to_dict()` on a pandas Series, so None
becomes NaN in the BACKFILL path exactly as in the live one. The 1,043 backfilled
`momentum_continuation` leads therefore include an unknown fraction that rest on a
crashed ADX — roughly a third of today's did.

**The +0.207R bucket-4 expectancy on 1,153 resolved leads is contaminated and should
not be quoted until the backfill and stop sweep are re-run.** It may well survive;
phantom leads are not necessarily losers. But it is not evidence right now.

### The Lead Cohort Report

Named so it can be asked for: **"run the cohort report"**, optionally scoped to a setup
or given reference tickers. `GET /api/reports/cohort`, page at `/reports`.

It segments the day's leads by market-cap band and puts signal quality, trade geometry
and fundamentals side by side. Two readings it is built to force:

* **Strength is not comparable across setups.** Each setup scores fit to its own
  pattern and they gate on different things — `strong_close_continuation` never looks
  at ADX, so SITM at 0.97 with ADX 14 is not a stronger claim than PLSE at 0.93 with
  ADX 69. Peers are grouped BY SETUP, never ranked globally.
* **Signal and geometry diverge.** 9 of the 11 `momentum_continuation` leads sit at
  R:R exactly 1.50 — the horizon's ATR cap, meaning no tighter structural level was
  found — while the `strong_close_continuation` group medians 2.00. The strongest
  signals carry the worst trade geometry.

Distribution on 2026-09-04: 69 of 103 leads under $10B, 8 above $100B. All 11
`momentum_continuation` leads fall between $1.3B and $54.6B — mega-caps rarely clear
ADX >= 20 while also outperforming SPY.

---

## 2026-09-17 — 906 of the most liquid US stocks were never in the universe

Found by a research request for NVO, which came back "not in universe". Its
`market_cap` was stored as **0.0**, and so were its `pe` and `profit_margin` — the
fundamentals had simply never been fetched for it.

The universe gate reads `market_cap >= 300e6`. Zero does not read as "unknown" there,
it reads as "too small", so the name is dropped silently. Checking every liquid,
current, common stock failing that gate: **906 of them had a market cap of exactly
zero**, including Oracle, TSM, Eli Lilly, JPMorgan, Exxon, Visa, UnitedHealth, Merck,
Johnson & Johnson, Mastercard, Coca-Cola, Home Depot, McDonald's and Procter & Gamble.

Essentially the entire NYSE large-cap complex. **Every lead this system has ever
produced was drawn from a universe missing most of the largest stocks in the market.**

### Why they were never fetched

`refresh_fundamentals_weekly` queues everything with `pe <= 0` and takes `pending[:cap]`
— the first 3,000 in whatever order the securities table happens to be in. Mega-caps sat
behind thousands of micro-caps and were never reached. The queue is now ordered by
20-day dollar volume, most traded first, so the names anyone would actually trade are
filled before the tail.

Compounding it: the weekly job had never been registered with launchd at all. The plist
existed in `deploy/` and had simply never been loaded — only `com.agentictrading.nightly`
was live. Fundamentals had not refreshed since 2026-08-23. Both fixed; the plist also
needed its `StartCalendarInterval` as an array to match the nightly's working form.

Result: universe **1,871 -> 2,370 names (+27%)**, and NVO is now a bucket-7 lead ranked
24th of 2,368.

**Standing rule added:** a vendor zero is not a measurement. `pe`, `pb`, `ps`, `peg` and
`ev_ebitda` already treat zero as missing after the 2026-08 fix; `market_cap` did not,
and it is the one field that decides whether a name exists at all.

---

## 2026-09-17 — backfill re-run: the bucket-4 edge survives, about a third smaller

The 2026-09-08 entry recorded that the +0.207R bucket-4 expectancy was contaminated by
the NaN-ADX defect and must not be quoted. Re-run on 50 dates (2024-07-23 to
2026-06-19), 2,518 leads, with the fix in place:

| bucket | leads | best expectancy | width | closure |
|---|---|---|---|---|
| 2 overnight | 1,126 | +0.137R | 1.50 ATR | 100% |
| 3 micro_swing | 175 | +0.138R | 2.50 ATR | 78% |
| 4 swing | 1,164 | +0.140R | 2.00 ATR | 100% |

Closure is 100% and flat across widths for buckets 2 and 4, so this is NOT the
selection effect that made the live ledger read +0.426R at 3 ATR — the comparison is
like-for-like.

**The edge is real and roughly +0.13R per trade, about two thirds of what was
previously claimed.** It remains IN-SAMPLE on one replay: the backfill replays current
setup logic on past dates, and those thresholds were calibrated on overlapping history.
Walk-forward confirmation on a held-out range is still outstanding before config
changes.

The sweep prefers wider stops than configured in every bucket (1.50 vs 1.00 at bucket 2,
2.00 vs 1.00 at bucket 4). **Not changed** — the 2026-09-02 entry records a stop-width
finding that reversed when the sample widened, and one replay is not enough.

---

## 2026-12-06 — Signal lab, first run: 18 passes, all short side, buckets 2-4

**Evidence:** `scripts/run_signal_lab.py --years 13` (spec
`docs/superpowers/specs/2026-12-06-signal-lab-design.md`), data through 2026-12-03.
468 tests (39 signals x buckets 2-7 x long/short), 3,276 dates, 5,476 tickers, split- and
dividend-adjusted returns, universe gated on RAW price >= $5 and RAW 20-day dollar volume
>= $1M. Pass bar: t >= 3 (Newey-West, lag 3h, fixed-b shrink — size ~0.0013 at every
horizon by simulation), >= 4/5 periods positive, positive in up AND down markets, not
redundant (> 0.8). Excess is measured against the average stock the signal could rank,
and against SPY. Runtime 515 s, peak memory 11.7 GB. Full table: `data/lab/runs/2026-12-03.md`.

**What passed (all SHORT):**

| bucket | signal | t | per trade vs avg stock | vs SPY |
|---|---|---|---|---|
| 2 (2d) | reversal_1d / 3d / 5d / 10d | 5.0 / 4.8 / 4.6 / 3.6 | +0.06-0.07% | +0.10-0.11% |
| 2 | return_skew, max_daily_return, mfi_reversal | 3.5 / 3.5 / 3.3 | +0.03-0.07% | +0.07-0.11% |
| 3 (5d) | reversal_1d / 3d / 5d / 10d | 5.4 / 4.5 / 3.9 / 3.5 | +0.11-0.15% | +0.18-0.22% |
| 3 | return_skew, mfi_reversal | 3.4 / 3.2 | +0.08% | +0.15% |
| 4 (21d) | reversal_3d / 5d / 1d / 10d, mfi_reversal | 3.0-3.3 | +0.21-0.28% | +0.49-0.56% |

In words: **stocks that just ran up, and lottery-like stocks (biggest one-day pops,
right-skewed returns), underperform the average stock over the next 2 to 21 days.** That
is short-term reversal plus the MAX / skewness effects, all well documented, and here
they hold in every one of five 2.6-year periods and in both up and down markets.

**What did not pass:**
- **No long-side signal in any bucket.** The mirror of reversal (buy recent losers) does
  not clear the bar; the effect lives on the short side.
- **Nothing in buckets 5-7.** Near miss: `bands_tight_vs_history` bucket 5 long, t 2.71.
- Low-volatility signals fail on the down-market test (negative in falling markets).
- The signals behind the current setups did not pass: `strong_close`, `near_52w_high`,
  `shallow_drawdown`, `ma_cross_trend`, `deep_pullback`.

**Consequences:**
1. **Bucket 2's live long setup `strong_close_continuation` bets against the one
   effect this lab confirms** (recent strength reverses at 1-21 days). Consistent with
   its live record. To be retired when lab leads replace the legacy setups (Phase 3).
2. The four `reversal_*` windows passed as separate signals because their pairwise
   correlation is below 0.8 — but they are one family. Phase 3 must cap a family's weight
   in the combined score, or the short list is reversal counted four times.
3. Long-side and long-horizon leads need information beyond prices: earnings, insider
   and sentiment data (Phase 2) are the next test.

**Methodology changes made during this build (recorded because they change numbers):**
- Universe gate and dollar volume on RAW prices. The first attempt gated on prices
  adjusted for later splits; 3,163 reverse splits since 2016 let future collapses into
  history and produced 15 spurious short passes in a smoke run, 0 after the fix.
- Newey-West lag = horizon (spec) was oversized at long horizons (P(t>=3) 0.014 at 63d
  vs 0.0013 nominal); replaced with lag 3h plus a fixed-b shrink, validated by simulation.
- Excess vs the ranked set, not the whole universe (young listings biased every leg).
- `add_professional` beta: SPY return now computed on the SPY series (was corrupted for
  mid-window listings) — affects `evaluate_factors.py` results too.
- The 2026-08-30 factor evaluation above used RAW unadjusted bars; its numbers include
  split artefacts and should be read with that in mind.

---

## 2026-12-06 — Signal lab Phase 2, first event run: earnings misses pass on the short side

**Evidence:** `scripts/run_signal_lab.py --years 13`, data through 2026-12-03, 564 tests (47 signals
scored x buckets 2-7 x long/short), 3,276 dates, 5,476 tickers, 677 s, peak memory 6.8 GB.
Event data: earnings calendar for all US stocks 2010+ (925,751 reports); insider filings
2010+ for the 951 companies above $10B market cap today (539,998 trades); sentiment scored
later (backfill 490/951, lab skips a family until its backfill is complete).

**New passes (2):** `earnings_surprise` SHORT — bucket 2 (t 4.26, +0.04%/trade vs average
stock, +0.07% vs SPY, 5/5 periods) and bucket 3 (t 3.38, +0.08%, +0.14% vs SPY, 5/5). Stocks
that just missed estimates keep underperforming for 2-5 days. Bucket 4 short near miss (t 2.81,
negative in down markets). `earnings_surprise_vs_price` is the same signal (rho 0.94, pruned).

**Did not pass:** the long side of earnings surprise (beats; t <= 1.3) — the drift lives in
misses; `earnings_reaction` (t <= 1.5); `late_in_quarter` / `fresh_report` (t <= 2.2); insider
buying long (best t 1.94 at bucket 2, 1.76 at bucket 4, positive in 5/5 periods) — measured on
large caps only, where insider purchases are least informative; re-test after the all-company
backfill (scheduled after the 2026-12-07 nightly).

**Consequences:** the short lists for buckets 2-3 gain a second, non-price family (earnings),
which matters for Phase 3's family cap. Long-side leads still have no validated signal.
Insider and sentiment verdicts are provisional until the all-company backfill completes.

---

## 2026-12-06 — Lab leads live on the Horizons page; legacy setups journaled only

From the next nightly, the Horizons page shows leads built only from signals that passed the
signal lab's bar (`scripts/precompute_lab_leads.py` → `data/lab_leads.parquet`). First build
(as of 2026-12-03, lab `2026-12-03:c66af6cb`): 20 short leads each in buckets 2, 3 and 4;
no long leads and nothing in buckets 5-7 ("No validated signal yet"). Runtime 167 s.

**How a lead is chosen:** each live signal's oriented percentile across the day's gated universe
(the lab's own panel code and gate, 20-name floor), mirrored for shorts; averaged within
family, then across families (family cap — the four reversal windows count once); tickers
missing more than half the signals skipped; one per ticker, max 3 per sector, top 20; stop and
target from the bucket's ATR bands, mirrored for shorts; hold = the bucket's lab horizon.

**Ledger:** lab leads are journaled beside legacy leads (`source`, `lab_version`, `hold_bars`,
`signals`). Outcomes are in the trade's direction; `fwd_hold`/`excess_hold` record the
stop-free return at the lab's horizon (the number the lab validated). Trades are simulated on
split-adjusted bars with levels rebased by later splits; horizon returns use total-return bars.
Fixed while building: short P&L was `entry/exit - 1` (overstated short wins; dormant because
every earlier lead was long).

The first build was NOT journaled: its data date (Dec 3) is before Friday's session, which has
already traded. The first journaled lab leads are the next nightly's, published before the open.

---

## 2026-12-07 — Large-cap ($2B+) lab and leads, a separate book

The lab now also tests every signal on stocks worth $2B+ that day
(`run_signal_lab.py --universe large` → `data/lab_large/`). Market-cap history is not
stored, so the point-in-time cap is the split-adjusted close that day × today's share count.
Large-cap leads use only the large lab's passed signals and rank only today's $2B+ stocks
(`data/lab_leads_large.parquet`); the ledger journals them as source `lab_large`. Horizons
has an All stocks / Large caps switch.

**First run (2026-12-04, 2,975 tickers, earnings + insider scored, sentiment pending):** 9 passes,
all short — reversal 1/3/5-day and earnings miss in buckets 2-3, earnings miss alone in
bucket 4 (t 3.07). Insider buying does not pass among large caps. No long passes; nothing in
buckets 5-7. First build: 20 short leads each in buckets 2-4, median cap $4.9B.

Also: a short's target is floored at a 90% decline (a 15%-ATR stock had a negative target),
and R:R / reward are computed from the real distances.

The weekly job runs both labs; the nightly builds both lead sets and journals both.

---

## 2026-12-16 — Conviction on every lead; Horizons shows longs and shorts again

Phase 3 made the Horizons page show lab-tested leads only, which removed the legacy buy
setups from the page (they were still built and journaled). That was a regression; the page
now reads `data/playbook.parquet` — every lead, long and short, from every source — sorted by
a conviction score. The lab endpoints are unchanged.

**Conviction** (`barstore.conviction`, `scripts/precompute_conviction.py`, after the lead
builders and before the ledger): deterministic, 0-100, five parts — evidence (tested signal /
setup / screen, moved by that book's live record from leads published before today), strength,
agreement (independent engines and kinds of data only: the lab's lists are one engine; reversal
and lottery signals are both price), conflicts (other side, deal-like calm; the earnings-inside-the-hold
penalty is inactive until the event store keeps upcoming report dates — follow-up) and fit (liquidity, stop distance, market regime). Tiers High >= 70, Medium 50-69, Low < 50.

**First scoring (2026-12-16 leads, SPY below its 50-day average):** shorts 57-84 (86 High, 34
Medium), longs 28-57 (14 Medium, 88 Low). The gap is the evidence: tested shorts with a positive
live record going with the market, against legacy setups whose live record is flat to negative.

**Ledger:** `conviction` and `conviction_parts` are journaled; outcomes carry `tier`; the nightly
report and `/api/playbook/track` show results by tier and side at 1/3/5/10 days and the planned
exit. Rows journaled before this are "Unscored". After 4-6 weeks the weights are re-fit on past
results only and checked on later ones; if High does not beat Low, the report says so.

## 2026-12-17 — Saved live watchlist, S&P 500 movers poller, intraday research history

**Live watchlist.** The Live page streamed an auto-picked 25 most-liquid stocks, held in
memory only. It now streams the user's own list: 46 names (indices, all 11 sectors, themes
and factors incl. MAGS and MTUM, cross-asset, VTI/SCHD and 17 stocks), seeded from
`config/live_watchlist.json` (tracked) into `data/live_watchlist.json` on the first edit.
Add/remove on the Live page saves the list and changes the open socket's subscription in
place (no reconnect). Hard cap 50 — EODHD's real-time limit per API token (trades channel);
an add past it is refused with a 422. The liquidity pick remains the fallback when no list
exists.

**Live data is temporary** (user's choice). Ticks are kept in memory plus a spill under
`data/live_tmp/<ET date>/` so a mid-day backend restart rebuilds the opening range, VWAP and
day volume (signal engines replay them with their leads dropped, so nothing is journaled
twice). Everything under `data/live_tmp` is deleted after 20:00 ET (post-market close) by
launchd `com.agentictrading.livepurge` (daily 5:05 PM PT) and at backend start. The intraday
leads journal is kept — it is the record that intraday signals will be scored against.

**S&P 500 movers.** `scripts/live_poll.py` (launchd `com.agentictrading.livepoll`, weekdays
6:25 AM PT) polls EODHD's delayed `real-time` quotes (15-20 min behind, 1 API call per symbol,
batches of 20) for the S&P 500 (latest SPY holdings snapshot) plus the watchlist — 536 symbols —
every 5 minutes 09:30-16:00 ET plus a 16:20 closing round: 80 rounds, about 43,000 calls a day.
Chosen as a launchd job rather than inside the backend because the backend is not always
running and the poll must not depend on the page being open; the backend only reads the polls.
Budget guard: before every round the vendor's own usage counter (`/api/user`, not metered) is
read; at 55,000 used the rounds drop to every 15 minutes, at 65,000 (or when the round itself
would cross it) polling stops for the day, so the evening download and the ~30,000-call
sentiment refresh keep their calls. (First set at 80k/90k; lowered 2026-12-17 because the
vendor's counter resets at 4 PM PT, so the morning poll and the 1:15-2:30 PM PT evening jobs
fall in the same counting day and 90k could leave sentiment ~10k short.) Holidays are detected from the data (SPY quote not dated
today after 09:50 ET), not a hard-coded calendar.

`/api/live/movers`: contribution to the index = SPY weight × return from the previous close;
top 10 up/down, sector sums, advancers/decliners, unusual volume. Quotes not dated today (the
first ~20 minutes after the open, or a holiday) are excluded, never counted as today's move. A
stream price newer than the quote replaces the price; volume always comes from the quote,
because the stream is one exchange (Cboe EDGX) and its volume is not comparable to the daily
average. Relative volume = volume / (20-day average daily volume × expected share of the day
by the quote's time), the expected share read from a measured U-shaped curve
(`data/intraday_hist/_volume_curve.json`, mean of the watchlist names' last year, ET-aligned)
— a straight line would call every normal open a surge. Linear is used, and labelled, only
until that curve exists.

**Intraday research history** (`scripts/ingest_intraday_hist.py`, `data/intraday_hist/`, kept
permanently): 5 years of 1-minute bars, pre/post market included, for the watchlist names —
118-day windows (vendor cap 120) at 5 calls each, ~80 calls a name, checkpointed and
budget-stopped like the poller. The 6 AM job tops it up (and backfills names added since),
non-fatally. Separate from `data/intraday_1m` (the earlier 90-day liquidity-universe ingest),
which is unchanged. This is the data step 4 (intraday strategy lab) tests on.

**New listings never entered the store.** The daily bulk update only extends tickers already
stored; `scripts/ingest_missing.py` existed but only ran by hand, while the nightly coverage
audit warned (391 missing). That is why ANT (Anthropic, listed 2026-11-18) was absent. It now
runs in the weekly job; run once on 2026-12-17: 369 tickers added (138 common, 231 ETFs), ANT
among them, and ANT's fundamentals fetched (market cap $1.76T).

## 2026-12-17 — Intraday strategy lab: seven strategies, none passes

`scripts/run_intraday_lab.py` (spec `docs/superpowers/specs/2026-12-17-intraday-lab-design.md`,
code `src/barstore/intraday_lab/`) tests seven pre-registered intraday strategies on the
watchlist's 1-minute research history (46 names, Dec 2021 – Dec 2026). Reproduce:
`BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_intraday_lab.py` (~25 s, no API calls);
output `data/intraday_lab/runs/<date>.md` + `<date>_trades.parquet`.

Rules, fixed before the first run: each strategy has a grid of ≤ 12 combos; the combo is
chosen on train (≤ 2024-12-31, highest day-aggregated t with ≥ 60 days) and judged only
out-of-sample on test (2025 →). t is computed on day-aggregated returns (one observation
per day — same-day trades share the market's move). Pass = test t ≥ 3, positive on SPY-up
and SPY-down days, ≥ 3 of 4 test half-years positive, and beating the baseline (the same
ticker/side/entry bar/planned exit taken every day of the period, so a time-of-day drift is
not mistaken for a signal). Signals read closed bars only and enter at the next bar's open
(the gap strategy enters 09:31); a bar touching stop and target counts as the stop.
Intraday prices are split-adjusted from `corporate_actions` (the vendor's intraday bars are
raw); sessions are ET with DST (bar 0 = 09:30 in both seasons); days with < 300 of 390
bars are dropped. No costs or sizing (out of scope).

First run (2026-12-17), test period, train-chosen combos — all FAIL:
ORB 30-min + 2R t 0.45; gap-and-go 1–2% confirmed t 0.89; VWAP rejection after 60 bars
t 1.90; stock-vs-sector revert at 10:00 t −0.80 (train t 2.37, 7/7 half-years — flipped
sign out of sample); lead-lag mega→index 15-min t −0.64 (train t 3.71 — the clearest
overfit); first→last half-hour momentum t −0.52; reversal-short entry timing t −0.62.
Negative results are recorded as such: nothing is promoted to a live alert. Closest
out-of-sample shapes (not chosen on train, so not eligible): fading gaps > 4% after a
15-minute confirmation (test +29 bps/trade, t 1.73, 4/4 half-years; train same sign) and
stock-vs-sector reversion at 12:00 (test t 2.08).

## 2026-12-19 — Flow: FINRA short data, pressure metrics, net buying (one pass)

Spec `docs/superpowers/specs/2026-12-19-flow-design.md`, code `src/barstore/flow/`. The user
asked how we can tell where marginal buying or selling is. Every trade has a buyer and a
seller, so what is measured is pressure: volume on up vs down days, where the close sits
in the range, who paid up (tick rule / bulk volume classification), and short selling.

Data (free, no EODHD calls), refreshed in the 6 AM run as warnings-only steps
(`scripts/ingest_finra.py update`, then `scripts/precompute_flow.py`):
- FINRA Reg SHO consolidated daily short-sale volume, `data/flow/short_volume/<date>.parquet`,
  2018-08-01 → (earlier days are not published as a consolidated file), 2,108 sessions.
  Published ~6 PM ET, after the evening run, so a day's file is used from the NEXT session.
  FINRA's TotalVolume is off-exchange only; short / FINRA volume and short / consolidated
  volume are both kept.
- FINRA short interest (public API, partitioned by settlement date),
  `data/flow/short_interest.parquet`, 215 settlement dates 2017-12-29 → 2026-11-30, 2.24M
  exchange-listed rows. The data has no publication date; a figure is used from 8 sessions
  after settlement (FINRA disseminates ~7 business days after).
- ETF flows from shares outstanding: skipped — EODHD gives one current figure per fund,
  not a daily history, so flows could not be tested.

Evaluation (`scripts/run_flow_eval.py`, ~10 min, no API calls; report
`data/flow/runs/<date>.md`): 14 metrics with directions fixed in advance, quintile spreads
at 5/21/63 sessions, all-stock and $2B+ universes, judged on a held-out test period (price
metrics 2018 →, FINRA metrics 2022 →) with the signal lab's pass bar plus a positive train
mean. First run (2026-12-18 data): **1 of 84 passes** — `short_of_consolidated_5`, all
stocks, 5 sessions: names whose recent volume was most heavily sold short underperform
those with the least, +0.23% per 5 days top-minus-bottom, t 3.46 (non-overlapping 3.30),
5/5 sub-periods, positive in up and down markets, train +0.20% (same sign); two-thirds of
it is the short leg. It is not significant at 21/63 days or in large caps (t 2.0–2.7).
Caveat recorded: off-exchange volume share (much of it retail) moves this ratio, so it
mixes short pressure with venue mix. The classic buying-pressure measures —
accumulation/distribution days, up/down volume, money flow, OBV — do NOT predict
cross-sectionally (accumulation is mildly negative at 5 days: short-term reversal).
Close location over 60 days at 63 sessions came closest among them (t 2.6, failed the
down-market test). Nothing is wired into the lab or the leads yet; the passing metric is
the candidate for the lab follow-up after the market-view branch merges.

Intraday: `IntradayState` keeps tick-rule net buying (buy, sell, net/total, cumulative
line by minute); `/api/intraday/netbuy` and the Live page's "Net buy" column with a
sparkline. One venue's trades (EDGX), temporary like every live tick, rebuilt from the
day's spill on restart. Intraday lab strategy 8 `net_buying` (bulk volume classification
on 1-minute bars, σ from the previous session; 8 combos fixed in advance;
`run_intraday_lab.py --strategies net_buying --tag net_buying`): FAIL — train-chosen
60-minute follow, test t 1.13, +2.2 bps a trade, 2/4 half-years.

## 2026-12-19 — Market View data, macro & industry lab, leaders signal family

Spec `docs/superpowers/specs/2026-12-19-market-view-design.md` (every input, signal and horizon
pre-registered before any run; amendments made while building are listed there).

**Data (`data/macro/`).** `series.parquet`: macro series with an `available` stamp (daily
values used from the next session; NFCI/claims from their release day; dollar and oil +7
days). FRED's keyless CSV endpoint blocked this machine (403 / silent timeouts) after two
series on 2026-12-19, so the updater stops asking FRED for the rest of a run once it blocks
and uses EODHD where a fallback exists (VIX.INDX, US10Y/US2Y/US3M.GBOND, DXY.INDX; the
10y-3m curve is derived). Credit spreads, NFCI, claims and breakevens stay absent until FRED
answers or a free FRED_API_KEY is set. `breadth.parquet` (1990-today: % above 50/200-day,
new highs/lows, advance/decline) and `industries.parquet` (172 sector/industry indexes,
equal and cap weight, previous-day membership, member returns clipped to [-50%, +100%]
after one unrecorded reverse split of +3,700% dominated an index) are built from our own
bars by `scripts/update_macro.py` — nightly last 260 sessions (pipeline.sh, non-fatal),
weekly full rebuild (~3 min) before the signal lab.

**Macro lab (`scripts/run_macro_lab.py`, weekly).** Train 2000-2015, test 2016-today. No macro
input passes the lab's bar on SPY, QQQ or IWM at 5/21/63 days. Short-horizon breadth and
trend lean contrarian (negative t, not significant). The steadiest is the 2-year yield's
63-day change (falling yields → stocks up): same sign in train and test for all three
indexes, t 1.4-3.0, but EODHD's 2-year history only starts in 2012. Nothing reached the
pre-registered train t >= 2 at SPY 21 days, so the composite is the plain average of all
inputs; its test timing t is -0.15 — it is a description of the backdrop, not a forecast.
`data/macro/regime.parquet` holds it daily for the Market View panel.

**Industry rotation.** Industry momentum (3-1, 6-1, 12-1 months, top fifth of industries vs
the average industry) is positive at 21 and 63 days in 4-5 of 5 periods, in up and down
markets, full-sample t 2.0-2.6 and test t 1.5-1.9 — consistent, below the t >= 3 bar.
Industry breadth and the rates/oil/dollar "macro fit" do not work.

**Leaders family (10 signals, family `leaders`).** None passes in either universe at any
bucket. Two are significant the OPPOSITE way from the declared orientation at 5 days:
new-listing momentum (biggest gainers since listing underperform, t -3.41 all stocks, -2.35
large) and strength vs own industry over 63 days (t -3.15 / -2.18) — short-term reversal,
as in the passing reversal shorts. The 6-month signals do better on the short side (the
weakest 6-month names keep lagging, large caps t 2.0-2.2 at 63 days) than on the long side.
Kept in the weekly lab so they enter lab leads automatically if they ever pass.

**Leader filter on the passing shorts (`scripts/study_leader_filter.py`).** Removing leaders
(near the high in a 5%+ SPY drawdown, or top-decile 63-day strength) from the bottom fifth
LOWERED t in 28 of 29 passing shorts across both universes (e.g. reversal_1d 5 days, all
stocks: 5.43 → 3.97). The recent big runners are the best reversal shorts on average, so the
filter is not adopted. LSCC (short 2026-12-16 at its relative-strength high) was an
unprofitable instance of a rule that pays on average.

Cost: the weekly all-stocks lab grew from ~12 to ~15 minutes; peak memory 9.5 GB.

## 2026-12-19 — Daily Book replay: no book passes (closest: all stocks, sector-neutral)

Spec `docs/superpowers/specs/2026-12-19-daily-book-design.md` (addendum = pre-registered
rules). `scripts/run_book_replay.py` (no API calls, ~12 min, ~8 GB) → `data/book/runs/<date>.md`
plus daily returns, train selection, metrics. Code `src/barstore/book/`
(composite, construct, replay). 100 longs + 100 shorts, lab-scored stocks, equal weight,
daily rebalance, next-open to next-open returns, SPY beta hedge; selection on train
(before 2022) only; verdict on 2022-01 → 2026-12.

Selected on train — all stocks: reversal_1d/3d/5d/10d, max_daily_return, weak_close,
mfi_reversal, bands_tight_vs_history, earnings_surprise, short_of_consolidated_5; large:
reversal_1d/3d, low_realized_vol, narrow_bands, max_daily_return, idiosyncratic_vol,
bands_tight_vs_history, earnings_surprise, short_of_consolidated_5.

Test (2022-2026), pass bar ≥55% positive days, ≥75% positive months, Sharpe ≥1.5, up and down:

| Universe / variant | Days + | Months + | Sharpe | Ann. | Worst month | Net beta | Verdict |
|---|---|---|---|---|---|---|---|
| All, unconstrained | 53.3% | 66.7% | 1.30 | +31.0% | -7.1% | -0.06 | fail |
| All, sector-neutral | 53.2% | 73.3% | 1.59 | +32.9% | -6.8% | -0.06 | fail (days, months) |
| Large, unconstrained | 52.2% | 65.0% | 1.01 | +22.7% | -12.0% | -0.13 | fail |
| Large, sector-neutral | 51.6% | 66.7% | 1.22 | +24.4% | -10.2% | -0.14 | fail |

All four books are positive in up and down markets and roughly beta-neutral; the binding
constraint is consistency (about 52-53% positive days). Weak layer: the short side is
regime-dependent — it LOST money in the train years (-5% to -8% a year, 2014-2021) and made
+7% to +20% a year in the test years; the long side is steady but modest. Per-group books:
the flow group (short_of_consolidated_5) alone is the steadiest (all stocks test Sharpe 2.58,
58% days, 78% months) but it was put in the candidate list because the flow evaluation had
already seen 2022+ data, so that number is not out of sample. Sensitivities (not verdict):
industry tilt lifts all-stock unconstrained to Sharpe 1.56 / 55.0% days / 70% months;
regime lean changes nothing. Data fix before the full run: 252-day betas clipped to [-1, 3]
(bad prints set the hedge to hundreds of times the book in a smoke run).

Not live: no nightly build, no Horizons section (spec: only if it passes).

## 2026-12-19 — Daily Book: probation tracker and replay v2

User decision: do both. Rules pre-registered in the spec's addendum 2 before any v2 run.

**Probation (live).** `scripts/precompute_book.py` (pipeline, non-fatal) builds tonight's book
with the replay's own code (signals from the latest untagged replay's `_chosen.json`),
journals it to `data/book/journal.parquet` (past days never rewritten), scores each day
next-open to following-open into `data/book/track.parquet`. Horizons has a "Daily Book" tab
labelled "Candidate — on probation"; review after 60 live sessions (Live = >= 55% positive
days and positive cumulative). Never feeds the ideas or conviction.

**Replay v2** (`run_book_replay.py --tag v2`, report `data/book/runs/2026-12-18_v2.md`; the
first replay's books reproduce exactly). All stocks, test 2022-26:

| Book | Days + | Months + | Sharpe | Ann. | Train Sharpe | Verdict |
|---|---|---|---|---|---|---|
| v2_industry, sector-neutral | 56.0% | 78.3% | 1.92 | +38.4% | 1.40 | PROMOTED |
| v2_sided_gated, sector-neutral | 55.5% | 70.0% | 1.78 | +36.2% | 1.51 | fail (months) |
| v2_sided, sector-neutral | 54.6% | 71.7% | 1.67 | +36.3% | 1.32 | fail |
| v2_industry, unconstrained | 55.0% | 70.0% | 1.56 | +35.2% | 1.38 | fail (months) |

No large-cap book passes (best 1.28). Side-specific selection finds no long-leg signal in all
stocks (two in large caps), so the long side stays weak. Caveat recorded in advance: the
industry group was suggested by the first replay's test results, so the promoted book's
test is not untouched; probation decides. The promoted book (`industry_sector_neutral`,
all stocks) is the Horizons default; the first-replay variants stay one click away.

## 2026-12-19 — Free flow sources and Schwab read-only market data

Spec docs/superpowers/specs/2026-12-19-flow-sources-design.md (inputs pre-registered before runs).
- **Schwab:** read-only market-data client (`src/barstore/schwab`): only GET /marketdata/v1/ and
  the OAuth token POST are possible (tested); the app must have ONLY the "Market Data
  Production" product. Login `scripts/schwab_auth.py login` (every 7 days); nightly
  option-chain snapshot `scripts/snapshot_options.py` (not scheduled until credentials exist).
  Tick-level trade flow is not available this way (needs the trading product — not used).
- **Macro lab:** SqueezeMetrics DIX/GEX (2011+) and CFTC E-mini positioning (2006+) via
  `update_macro.py positioning` (nightly in `all`). None passes (best GEX train t 2.1-2.3 at
  5d, test < 1.8; DIX test t 2.0 QQQ 5d). These late inputs never enter the regime through
  the "none qualified" fallback, so the Market View regime is unchanged.
- **Flow lab:** FINRA weekly ATS (dark pool) and non-ATS OTC (wholesaler) volume per stock,
  2021-12 onward (the API keeps ~5 years), `ingest_offexchange.py` (6 AM run) and
  `run_offexchange_eval.py`. 0 of 12 pass; dark-pool share jumps +5 bp at 5d (t 1.3);
  retail-share jumps lean the opposite of the declared direction (not flipped).
- **13F:** deferred — needs a CUSIP -> ticker map (not stored today).

## 2026-12-20 — FRED key added; credit input uses one series

FRED_API_KEY is in .env; the official API now serves VIX, Treasuries, the curve, Baa and
high-yield spreads, the dollar, oil, breakevens, NFCI and claims. None of the newly
available inputs (credit level/change, NFCI, claims, breakevens) passes the macro lab bar.
FRED now keeps only ~3 years of the ICE high-yield spread, so `credit_level` uses the Baa
spread whenever the high-yield history does not reach the train start — never a splice
(the splice made today's credit reading look extreme). These inputs were in the original
Market View spec, so they enter the "none qualified" fallback composite: today's label
moves from risk-off (-0.53) to neutral (-0.45); 11% of historical days change label.

## 2026-12-21 — First long-side passes; upcoming earnings calendar

Pre-registered 9 long candidates (spec 2026-12-21-long-side-signals-design.md), lab bar,
13 years. Long passes: beat_streak bucket 2 (all t 3.32, large t 3.56) and bucket 3 (large
t 3.03); sue_yoy bucket 2 (all t 3.03). They beat the average stock the signal could pick,
not SPY (mean_vs_spy slightly negative), and the edge is small (~2.4 bp per 2 days).
Short passes: beat_streak (misses keep falling) and beat_and_oversold (names that ran
after a beat give back) — overlap the existing earnings/reversal shorts. Short interest
change, days to cover, insider-after-drop and the industry combinations: no pass.
Next: register beat_streak and sue_yoy in the weekly lab catalog so passing longs reach
Horizons through the normal path.

Nightly event update now stores scheduled reports for the next 90 days in
data/earnings_upcoming.parquet (replaced whole); the conviction score's earnings-ahead
penalty is active. The vendor lists ~1,700 names, mostly dates within six weeks.

## 2026-12-21 — Schwab market data connected (read-only)

The user's Schwab app has only "Market Data Production"; keys in .env, login token in
data/schwab/token.json (owner-only). Verified: quotes and option chains work; our client's
guard blocks every /trader/ path and any non-market-data method before a request is sent.
No request was sent to an account endpoint, even to confirm Schwab refuses it — the user
asked that nothing touch the accounts. Option-chain snapshots run weekdays 12:30 PM PT
(launchd com.agentictrading.options) into data/options/. Schwab's login lasts 7 days
(their rule); the Pre-market briefing shows days left and turns amber at <= 2 days.

## 2026-12-24 — Why the 1–12 month longs trail SPY; their record is now judged on a month

Live legacy leads, Aug 28 – Dec 22, 21-session return minus SPY: bucket 5 -2.9%, bucket 6
-4.2%, bucket 7 -0.6%. What explains it:

- **Momentum reversal.** Buckets 5–6 pick from the top momentum fifth (average quintile 3.9 of
  0–4). In October's leads that fifth trailed the average stock by 4.2 points, and buckets 5
  and 6 trailed it by 6.2 and 8.3. November was about level.
- **Not only momentum.** Against stocks with the same momentum and volatility, bucket 5 is
  -1.6 points (t -1.7) and bucket 6 -3.0 (t -3.7).
- **The higher-ranked half did worse** in all three buckets (bucket 6: -5.5 vs -2.5 points
  against the average stock).

Limits: about four months, with overlapping 21-session windows, so this is three or four
independent observations and the t values flatter it. No reversal of the model is justified.
The 13-year lab agrees there is nothing proven to rank on: no long signal passes in buckets
5–7 (momentum_6_1 in bucket 6 is t 1.49).

Defect found on the way: the conviction score and the lead card judged these books on their
first 5 sessions, because legacy leads have no single holding period. Bucket 6 showed -1.2%
instead of -4.2%. Books held a month or longer are now judged at 21 sessions (10 until 30
leads are that old), and the card says how long.

## 2026-12-24 — Eight long signals for 1–6 month holds: none pass

Pre-registered (specs/2026-12-24-long-hold-signals-design.md), 13 years, all stocks and large
caps: 0 of 48 long tests pass. Closest: tight_after_beats in all stocks, bucket 4 t 3.01 but it
loses to the average stock in falling markets, bucket 5 t 2.67, bucket 6 t 2.47; then
confirmed_surprise, bucket 4 t 2.60. The bar was not moved and nothing enters the catalog.

47 of the 48 long legs trailed SPY, though 45 beat the average stock: over these 13 years the
average stock lagged SPY by more than any of these signals added. So a long-only list at these
horizons starts behind SPY; the same edge is only visible against other stocks.

Not claimed (shorts were printed, not the question): tight_after_beats passes SHORT — wide bands
after misses — in bucket 2 (all, t 3.41) and bucket 4 (all t 3.15, large t 3.26). It overlaps the
earnings-miss shorts already live; adding it needs its own pre-registered redundancy check.

## 2026-12-24 — Wide bands after misses add nothing to the live shorts

Pre-registered (specs/2026-12-24-short-increment-test-design.md), 13 years, the three cells where
tight_after_beats had passed short. All three fail, so it stays out of the catalog:

| Cell | Beyond earnings misses (needs t 3) | Better short list (needs t 2) | Top 20 names, per holding period |
|---|---|---|---|
| all stocks, bucket 2 | t 1.57 | t -1.62, worse in 5 of 5 periods | -0.03 points |
| all stocks, bucket 4 | t 1.67 | t 1.47, better in 3 of 5 | +0.17 points |
| large caps, bucket 4 | t 1.16 | t -0.36, better in 3 of 5 | -0.17 points |

It is not a copy by rank correlation (0.70 with beat_streak, limit 0.8), but its edge is the
earnings misses: with those held equal, too little is left. Holding band width equal instead, the
rest passes in all three (t 4.61, 3.22, 3.27). Wide bands are not the useful half.

The lab's 0.8 correlation rule alone would have let this in. A combination built from a live
signal should face this test (barstore.lab.increment) before it gets a vote.

## 2026-12-24 — The conviction score does not sort tested leads

Pre-registered (specs/2026-12-24-conviction-check-design.md): the nine tested lists rebuilt daily
for 13 years, scored with the conviction points that differ between names on a list. Favourites
minus the others, basis points per day held, t in brackets:

| Part | Longs | Shorts |
|---|---|---|
| **Whole score** (upper vs lower half of the top 20) | -0.3 (-0.30) | -0.9 (-0.81) |
| strength (top 20 vs rest of the top fifth) | -0.4 (-0.76) | **+8.5 (6.74) supported** |
| 2+ kinds of data | not testable | +3.4 (3.50), not in falling markets: no evidence |
| insider buying | 0.0 (0.01) | not used |
| report in the last 30 days | +0.1 (0.11) | 0.0 (0.05) |
| no report ahead | -1.2 (-0.65) | +1.1 (1.15) |
| not a calm stock | +2.0 (0.63) | -0.1 (-0.07) |
| $20M+ a day | +0.6 (0.82) | **-1.7 (-3.89) backwards** |
| going with the market | -8.8 (-2.16) | -6.8 (-2.22) |

So on tested lists a 75 has not beaten a 65. Being on the short list at all is what counts, and
that comes from the signals. The short strength figure is flattered: those signals were picked on
this history. The long signals are earnings streaks capped at 8, so many names tie at the top.

Not tested: the gap between tested and setup leads, agreement with another engine's list, the
live-record adjustment. No weights were changed or fitted. By the rules, every part except short
strength is up for a zero weight; the user decides.

## 2026-12-24 — Simpler conviction score for tested leads (score version 2)

Follows the check above (specs/2026-12-24-simple-score-design.md). Tested shorts: list evidence plus
strength. Tested longs: list evidence plus the same strength for every name. No points for insider
buying, fresh reports, liquidity, market trend or kinds of data; a report due in the hold and a
barely moving stock are notes on the card. Agreement and conflict with another engine's list stay,
untested. Setup leads keep the old formula, untested.

Upper vs lower half of the top 20, pooled shorts, 13 years: old score t -0.81, strength plus a +3
data bonus t 2.99, strength alone t 7.30 (8.4 basis points a day). The bonus was dropped after
seeing this. It is the history the signals were chosen on, so the live record decides: scores carry
a version, and the page shows the two versions' records apart.

## 2026-12-24 — Bars mangled around splits: 130 stocks corrected, and a guard

Re-downloading a day on the morning of a split can return the day before it already multiplied or
divided by the ratio (EMBJ, Nov 13: 314.92 for 78.73). It reads as a crash and put EMBJ, SPWR and FLD
on short lists. About one in five recent splits was affected.

One-time fix to the live store: against the vendor's per-ticker history, the day or days before the
split were corrected for 59 stocks and the whole history replaced for 71 (Monster Beverage among
them), only where that left fewer moves the recorded splits do not explain. 229 others differed but
the vendor's version was no better, so they were left. 1,082 rows the vendor no longer publishes went
with the replaced histories. Berkshire Hathaway B was added (ingest_missing.py skips symbols with a
dash). Copies of the old files: data/backup-2026-12-24-splits/.

Guard: `update_daily.repair_split_bars` repeats the check for splits of the last 10 days on every
update (one call per split). It takes the vendor's rows only when they fit the splits better, and a
failure never stops the update.

## 2026-12-25 — One list on the home page, rule frozen for 60 sessions

About 300 leads a day, most without a tested edge, hid the group that works. The home page now shows
one list (`barstore.focus`): the 10 strongest all-stock tested shorts from the 5-session list, with the
record of exactly that rule: next open to the close 5 sessions after the list date, no stop or target.
Before the freeze (Dec 4-17, 96 picks): +3.3% each, +4.3 points against SPY, 51% gained, worst -46%.
Those days were seen before the rule was chosen, so the page keeps them apart from the live record,
which starts 2026-12-28 and is reviewed after 60 sessions. No change to the rule before then.
Every other lead stays under All ideas; the old home page is now Screener.

Also fixed: the nightly flow metrics stopped on Dec 25 because eleven new listings had only short
interest that was not published yet.

## 2026-12-25 — Big moves: jumps without earnings fall back, drops do not bounce

Specs `2026-12-25-overreaction-design.md` (rules first; follow-up checks written after the first run)
and `2026-12-25-news-study-design.md`. Moves of 10%+, $5+ and $5M+/day the day before, entry next open.

| Group, 2014–2026 | Moves | 5 days vs SPY | 21 days vs SPY | vs equally jumpy stocks, 5 / 21 days |
|---|---|---|---|---|
| Short a jump, no earnings | 33,475 | +1.13 points, t 5.9 | +2.31, t 4.2 | +0.78, t 6.2 / +1.76, t 6.5 |
| Short a 20%+ jump, no earnings | 4,475 | +2.28, t 6.2 | +5.86, t 5.1 | +2.21, t 6.2 / +5.17, t 6.9 |
| Buy a drop, no earnings | 26,926 | -0.21, t -6.0 | -1.61, t -4.0 | -0.25, t -5.9 / -1.05, t -4.4 |
| Buy such a drop on a day SPY fell 2%+ | 8,859 (104 days) | +0.53, t 0.3 | +1.29, t 0.3 | +0.39, t 0.7 / +0.70, t -0.1 |

Moves on earnings: no pattern in either direction at 1, 5 or 21 days. By reason (6,500 sampled moves,
2021–26): jumps with no story found fall back (5 days +1.23, t 4.0); drops with no story keep lagging
(21 days -4.30, t 4.1). Over half the moves had no story in our feed, so "no story found" is not proof of
no news. Drug news on drops and deals on jumps: no evidence. The other reasons had fewer than 100
moves and are not judged; legal trouble (32 drops, +2.5 and +7.9 points) looks interesting but proves nothing.

Article COUNTS add nothing to the live short list: quiet minus news-heavy run-ups -0.02 points,
t -0.5 in the strongest fifth; +0.38, t 1.5 in the top 20.

This overlaps the reversal shorts already live; it is context on the News movers page, not a new lead
source, and the frozen one-list rule is unchanged. Averages hide squeezes (next entry).

## 2026-12-25 — The one-list rule over 13 years

`scripts/run_one_list_history.py`: +0.58% per 5-session list (t 2.5), +0.81 points vs SPY (t 3.9), +0.78 vs
equally jumpy stocks (t 8.4). About zero in 2014–19, ahead of SPY every year 2020–26. 54% of picks gained;
the worst pick lost 860% and the worst list 97%. Descriptive only: the signals were chosen on this history.

## 2026-12-25 — Stops halve the edge; bigger names keep it

Spec `2026-12-25-stops-and-library-tests-design.md`. The one-list rule over 13 years, per 5-session list:

| Rule | vs SPY | t | Worst trade | Worst list |
|---|---|---|---|---|
| Any size, no stop | +0.80 | 3.9 | -860% | -97% |
| Any size, 10% / 20% / 30% / 50% stop | +0.40 / +0.46 / +0.49 / +0.45 | 4.0 / 3.7 / 3.4 / 2.9 | -150% to -159% | -19% to -32% |
| $20M+ a day, no stop | +0.73, 5 of 5 periods | 4.4 | -505% | -54% |
| $20M+ a day, 20% stop | +0.41 | 3.5 | -153% | -20% |
| $50M+ a day, no stop | +0.54 | 3.5 | -505% | -54% |

No stop is "useful" by the rule set beforehand (keep 80% of the gain in 2020-22 and 2023-26; the best keeps
61% and 66%). Stops do cut the disasters, and a gap can still jump over them. The $20M+ list passes the bar
and becomes the second practice list (`barstore.practice.bigger`), checked to pick the same names as the
replay. The frozen home-page rule is unchanged.

**Bad prices.** The first run's worst trade (-1,995%) was AIFU: its reverse split was recorded a day late.
`barstore/lab/bad_prices.py` drops trades on such prices (8 of 32,701 picks; 37 of 75,264 big moves; no
conclusion changed). SMX, the -860%, was a real run of more than 1,000%. The stored split dates are
not corrected yet (AIFU 2026-06, SLTE 2026-12 are a session late).

**Library strategies.** Pre-earnings run-up beats the average stock (+0.17 points, t 3.1, 5 of 5) but not
SPY (+0.04 per trade, t 1.1). Trend following on 8 ETFs: Sharpe 0.82 against 0.66 for holding, but level in the second
half, so not a pass; worst monthly fall 9% against 35%. Overnight SPY t 2.7. No edge: seasonal pattern (t 0.6),
turn of the month (t 1.3), long-term reversal (t -0.7).

## 2026-12-25 — A macro view and the news, before the open

The user trades on the morning's information, so both are built by `scripts/precompute_morning.py` with the briefing
at 5:45 and 6:15 AM PT (and the macro view again each evening on closing prices). `/morning` shows both; `/market`
opens with the whole macro view. The weekly risk label is no longer shown in the briefing.

**Macro view** (`barstore.macro.view`): 25 checks in 8 groups, rules and the ±0.25 cuts fixed before any result was
seen. SPY's next 21 sessions (`scripts/run_macro_view_study.py`):

| 2010–2026 | Days | Average return | Closed 5%+ lower at some point |
|---|---|---|---|
| Risk-on | 2,316 | +1.0% | 11% |
| Mixed | 1,468 | +1.4% | 16% |
| Risk-off | 466 | +1.1% | 41% |

It does not predict direction; it does flag danger, in every period tested. So it sets how careful to be, not the
side. The rule on the page is step 1 of the user's sequence, not locked yet, and untested on single stocks. Economic
figures are used from their release dates, but in their latest revised form.

**News**: headlines from public feeds (CNBC, MarketWatch, WSJ, BBC, the Fed) filtered by fixed topic words; stocks up or
down 3%+ since the close (1.5%+ over $50B) among those trading $20M+ a day, with the headline behind the move.

**Pre-market prices**: late-reported trades arrive far from the market (AON "-7.4%" with a bid of 322 and a trade at
305). A price now counts only near a narrow bid-ask range, in the briefing's gaps and stop flags too.

## 2026-12-25 — The user's order of work; currencies and countries in the macro view

The user's sequence: 1 global macro, 2 industries, 3 trending stocks with solid news, 4 individual stock trades. The
menu follows it and keeps every page. The industry view is next, once the user calls the macro view solid.

`barstore.macro.world` adds 16 currency pairs and 13 countries or regions (stock fund, currency, headlines of the past
4 days from local and world feeds, figures released and due). Information only: none of it enters the macro score.

## 2026-12-25 — Markets board, CDS and stored history

**Board** (`barstore.macro.board`): stocks, yields, curves, CDS, corporate spreads, commodities, dollar, crypto and
volatility over 1, 3, 5, 10, 21, 63, 126 and 252 sessions and the year to date. Shading = the move divided by that
market's own normal move for the same number of days (daily changes of the year before it). Information only.

**CDS indexes** (`barstore.macro.cds`): median of the day's new trades in the public swap repository. Changes are
joined within one maturity, so the March and September switch of series is not a move. High yield and emerging markets
trade in price; their spreads are approximate.

**Company CDS** (`barstore.macro.company_cds`): only trades that state a spread, near five years, medians over two
weeks. Spreads worked out of upfront payments matched stated ones (within 15%) only 42% of the time, so they are not
used. Worsening = up 10+ bp and 10%+ over a month, or over three months without a 5%+ fall in the last one: cuts chosen
by judgement, not tested against stock returns. Country CDS trade too rarely to follow daily.

**History**: `data/macro/markets.parquet` (value and first-seen time), `cds.parquet`, `company_cds.parquet`, and each
pre-open brief in `data/macro/mornings/`, which was overwritten before.

## 2026-12-25 — Industry view (step 2), one rule

`/industries` (`barstore.macro.industry`): the 11 sector funds and about 127 industries (own equal-weight indexes) over the board's nine periods, the strongest
and weakest stocks above $2B inside each, and sector headlines. Built each morning, and each evening after the indicators.

**Rule**: industries ranked by return from 126 to 21 sessions ago (chosen from the 2026-12-19 lab: the ranking already
used by the promoted Daily Book). Strongest fifth against weakest fifth, entered at the next close, 2000–2026
(`scripts/run_industry_view_study.py`):

| Average industry is | Next 21 sessions | Next 63 sessions |
|---|---|---|
| Above its 200-day average (79% of days) | +0.7% (t 2.4) | +1.7% (t 2.6), 5 of 5 periods |
| Below it | -1.1% (t -1.3) | -2.0% (t -1.0) |

Under the lab's bar of t 3, and +0.04% over 21 sessions since 2021. The split by market direction is the known momentum
reversal in falling markets, but it was looked at together with the unsplit result, so it is not a clean test. The page
uses it only to say where to look, and says "does not count now" below the average. Leading, weakening, improving and
lagging quadrants (1- and 3-month strength) were also measured: no effect (all t under 1.3), so they are not shown.

## 2026-12-25 — Every headline is kept

`data/news/<YYYY-MM>.jsonl` (`barstore.news_store`): when we first saw it, when it was published, source, title, link and
where it came from (market, world, a sector, a stock). `scripts/collect_news.py` reads the 41 public feeds every 30 minutes
(launchd `com.agentictrading.news`), because they only hold their newest 10 to 30 stories. Stock articles from EODHD are
kept whenever a job asks for them, with its symbols and sentiment score; EODHD serves older ones on request.
`seen_at` is what a test may use: a headline counts from then, not from its published time. Purge by deleting a month.

## 2026-12-25 — Trending stocks with solid news: no edge in the news, one short setup passes

Spec `docs/superpowers/specs/2026-12-25-trending-news-design.md`, written before the run. `scripts/run_trending_news_study.py`, results
`data/lab/runs/2026-12-24_trending_news.json`. $20M+ a day stocks, entry at the next open. After 21 sessions:

| Setup | Trades | vs average stock | vs SPY | Won vs SPY | t |
|---|---|---|---|---|---|
| Buy: beat, jump, uptrend | 5,231 | +0.03% | -0.06% | 49% | -0.2 |
| Buy: other solid news, jump, uptrend | 354 | -2.1% | -1.9% | 42% | -0.6 |
| Short: miss, drop, downtrend | 1,870 | -0.1% | -0.3% | 52% | 0.1 |
| Short: other solid news, drop, downtrend | 225 | -3.6% | -4.7% | 41% | -1.1 |
| **Short: 10%+ jump, no story, not earnings** | 3,992 | +2.5% | +1.3% | 59% | 3.1, 5 of 5 |
| Short: 10%+ drop, no story, not earnings | 2,941 | +1.4% | -0.2% | 56% | 2.2 |

1 of 18 tests (six setups, 5/21/63 sessions) passed, barely above the bar. **Verdict:** knowing the news, with or without the trend, does not
say what a stock does next, for buys or shorts. The no-story jump was known from the earlier study, so it was also checked on the 3,069 moves
not used there: +2.5%, t 2.99. Its limits: against SPY it lost in 2023 (-0.5%) and 2025 (-1.5%), and the worst trade lost over nine times its size.

**Change.** New page "Trending with news" (`/trending`, `barstore.trending`, section `trending` of data/morning.json): stocks in play both ways, the
reason, volume, trend, industry rank and CDS, and the table above. No lead or rule changed. `barstore.headline_grade` is a stricter reading used
for the page only: the study's keyword rules let in market-size reports and opinion. It is untested as a signal, and analyst calls do not count
as solid there although they did in the study. The "tested short" mark keeps the study's own reading.

## 2026-12-25 — Step 4, whole trade plans: 0 of 48 pass

Spec `docs/superpowers/specs/2026-12-25-trade-plans-design.md`. Four buy setups and their mirror shorts, three exit plans (stop and target, trailing stop,
time only), 2014-2026, $20M+ a day stocks. `scripts/run_trade_plan_study.py`, with `--gated` for the user's order of work.

- **Any market, any industry:** every buy setup made money (+0.1% to +2.3% a trade) because the market rose; against the average stock over the
  same days the best t is 1.1. Shorts lost money as traded in all 12 (-0.2% to -3.1%); the best against the average stock is the rally in a downtrend, t 2.2.
- **Market, then industry, then stock:** 10 of 12 buy plans did better against SPY than without the gates. Best: leader dip (top-fifth stock 5-15% off its high, strong
  industry, SPY above its 200-day), +0.94% in 10 sessions, +0.50 against SPY, 4 of 5 periods, but t 1.4. **Shorting weak stocks in weak
  industries below SPY's 200-day average was worse than doing nothing: all 12 lost, -0.6% to -7.2% a trade.**
- **Exits:** no stop or target turned a failing entry into a passing one. Trailing stops won 26-42% of the time.

**Verdict:** no plan becomes a tested setup, so the 2003-2013 check was not used and stays unseen. Library rows for breakouts and pullbacks updated. New:
`barstore.lab.fast_bars` loads 3,300 stocks over 14 years in 7 seconds (was over 8 minutes), checked equal to `load_adjusted_bars`.

## 2026-12-25 — Industry correlation with the indexes: a picture, not a signal

Spec `docs/superpowers/specs/2026-12-25-industry-correlation-design.md`, 2000-2026, `scripts/run_industry_correlation_study.py`. None of the tests passes. Closest: the most
correlated fifth trails the average industry by 0.24% over 21 sessions (t 2.6), but 0.40% in the first half and 0.07% in the second. SPY after unusually tight
periods (top fifth of three years): +1.65% in 21 sessions against 0.77% on average, t 1.1. No industry of 83 led SPY at t 3 even in 2000-2012, and the
two halves' t values are negatively related (-0.23). **Change:** page `/correlation` (section `correlation` of data/morning.json) shows correlation, beta, change and
the return the index does not explain, with these results. No rule changed.

## 2026-12-25 — Strategies built on correlation: 0 of 15 pass; the page shows ETFs and a timeline

Spec `docs/superpowers/specs/2026-12-25-correlation-strategies-design.md`, `scripts/run_correlation_strategy_study.py`. 45 industry ETFs ($10M+ a day), 2006-2026; stocks 2014-2026.

| Strategy | Result |
|---|---|
| ETF pairs at 2 standard deviations, 5 / 10 / 21 sessions | 0.00% / +0.01% / -0.05% a trade, t 0.0 / 0.1 / -0.4; 53% won over 5 sessions |
| Stock against its ETF (s-score 1.25), short, 5 / 10 sessions | +0.06% / +0.12%, 5 of 5 periods, t 1.9 / 1.8; second half a third of the first |
| The same, buy | +0.05% / +0.05%, t 1.2 / 0.8 |
| Residual momentum in ETFs, 21 / 63 sessions | buy +0.15% / +0.27%, short +0.13% / +0.37%, t 0.5 to 0.8 |
| Following an ETF that breaks away from SPY | -0.07% to -0.64%, no edge either way |

The decline fits the published record (Do & Faff 2010 on pairs; Avellaneda & Lee 2010 after 2002). After the first run three industries (footwear, apparel makers, power producers) moved
to an ETF that fits them better, chosen on fit and not on returns; the numbers above are the rerun, and the first run differed by at most 0.01 points.

**Change.** `/correlation` now shows stretched ETF pairs (a buy and a short each, marked as unproven), correlation with SPY, QQQ and IWM from 1 day to 1 year for 45 ETFs, each ETF's
industries with how well it follows them, and Cboe's 3-month implied correlation. 1, 5 and 10 days use 15-minute moves from the vendor's 5-minute bars: one day has a single daily
move. About 240 more API calls a run. No rule or lead changed.

## 2026-12-26 — Practice trades for the dip buys and the ETF pairs; pair order fixed

The user approved practice trades on the two ideas, unproven as they are: `src/barstore/practice_plans.py`, `scripts/precompute_practice_plans.py`, `/practice`. Rules as tested on 2026-12-25:
leader dips with the market and industry gates (time plan) and ETF pairs at 2 standard deviations, next open to the close 10 sessions later. Own log (`practice_plans_log.parquet`),
written before the open or not at all. The two frozen short lists and their log are unchanged. One difference from the tests: a pair is not entered again while its trade is open, and
at most 8 pairs a day with no ETF in more than 2. A few months of practice trades cannot prove an edge of this size; they show whether live results look like the test.

**Fixed.** `/correlation` listed pairs in the ETF map's order, the study in alphabetical order. Beta of A on B is not one over beta of B on A, so borderline pairs differed (COPX/XME 2.25
one way, 1.68 the other). `relative.stretched` now always uses the study's order; the study's results are unaffected.

## 2026-12-26 — Today shows buys and shorts; Industry view names the ETF

The user's standing request: every list has both sides. The home page now opens with the day's dip buys (same rule and log as the practice trades, 10 strongest over six months, marked
not proven, stop and target from the tested swing plan: 2 and 3 average daily ranges) above the frozen short list, which is unchanged. When SPY is below its 200-day average the buy
rule has no names, and the page says so. The Industry view shows the closest ETF for each industry, grey when its one-year correlation is under 0.60.

## 2026-12-26 — Built-in screens, and fundamentals that stay fresh

**Screens.** The user's 11 (bargains, short-term bull ride, deep value, bottom fishing, quality dividends, dividend growers, high-yield LP/LLC/trusts, undervalued, earnings momentum, price
momentum, large caps against SPY) plus five short-side mirrors, in `src/barstore/screens.py`; rules in words sit beside the code and on `/screener`. They are filters, not tested
signals: every day's picks go to `screens_log.parquet` so each screen can be scored later.

**Fundamentals.** `refresh_fundamentals_weekly.py` only fills blanks, so stored values aged: 60% of earnings-a-share figures were more than 5% off. `fetch_fundamentals.py` now refreshes
every covered stock weekly (about 2,760 stocks, 27,600 calls) into `data/fundamentals/`, with every reported quarter and its filing date, which makes point-in-time tests of value and
quality possible. The old columns in `securities.parquet` are unchanged.

**Guards.** Ratios use last night's price. Left blank: companies reporting in another currency; share counts that do not fit the vendor's company value (second share classes, receipts);
forecasts still in pre-split dollars (SNDK); company-value ratios for financials.

**Fixed the same day.** `metrics.parquet` was computed on prices not adjusted for splits: 47 of 2,655 stocks had a 6-month return more than 10% wrong (SNDK, CRWD, HON, APH, MNST,
CTVA), feeding Trending and All ideas. `barstore/splits.py` now puts older bars in today's shares, but only for splits the prices show: 5 of 85 recent ones do not match on the
recorded day (LILAK, MSGK, ALM, SPGI, J). The screens leave out stocks whose recorded split is on the wrong day or not visible.

## 2026-12-26 — Moving averages: 16 screens live, 0 of 80 tests pass

Spec `docs/superpowers/specs/2026-12-26-moving-averages-design.md` (rules committed before the run), `scripts/run_moving_average_study.py`, 2014-2026, $20M+ a day. The user's eight
lengths (5 to 252 sessions). Screens and study share `src/barstore/averages.py`; the page shows each screen's own result.

- **Setups (48 tests):** best is buying the snap-back (2.5+ ATR under the 20-day, still in an uptrend): +0.77% in 10 sessions, +0.19 against SPY, 55% win, t 1.3. All 24 shorts lost as
  traded; the mirror snap-back did best against the average stock (+0.46, t 1.7) but still -0.11% a trade.
- **Lengths (32 tests):** buying the first close above an average after 20 closes below it did worse than the average stock at every length (20-day t -2.5, 60-day t -2.7).
  Closest to passing: shorting the first close below the 180-day after 20 closes above, t 2.8, 5 of 5 periods, but -0.20% a trade as traded and nothing in the second half.
- Nothing reached the 2003-2013 check, so it stays unseen. No setup becomes a tested signal; daily picks go to `screens_log.parquet`.

## 2026-12-26 — Technical indicators: 36 more screens live, 0 of 108 tests pass

Spec `docs/superpowers/specs/2026-12-26-indicators-design.md` (rules committed before the run), `src/barstore/technicals.py`, textbook settings, 2014-2026, $20M+ a day. RSI, RSI
divergence, MACD (signal and zero line), stochastic, CCI, money flow index, Bollinger return and squeeze, ADX, Aroon, Donchian, Supertrend, Ichimoku, 20-session VWAP, volume thrust,
on-balance volume, and ten readings combined ("Indicators agree").

- **All 54 buy tests trailed SPY**; every one made money only because the market rose. **All 54 shorts lost as traded.** Best t 1.6, none near 3.
- **Agreement adds nothing:** 9 of 10 readings up made +0.35% in 10 sessions against SPY's +0.41% (t -1.4).
- **Chasing a volume thrust did worse than the average stock** (t -2.1, 0 of 5 periods).
- With the averages, 188 technical tests in one day and no pass: price-and-volume signals known to everyone are not an edge on their own here. The next work should use company data.

## 2026-12-26 — Index funds on the correlation and macro pages

At the user's request MDY, IWM, QQQ, QQQM, QQQI and SPMO sit in their own "Index funds" group on `/correlation` and under US stocks on `/market`. They are kept out of the
ETF pair trades (`relative.stretched`), whose study covered the 45 industry funds only. QQQM and QQQI are left out of "unusual moves", since QQQ stands for the same index.
## 2026-12-24 — RK27/45/99/198/279, first round: momentum leaders do not beat the S&P dependably

Pre-registered (specs/2026-12-24-rk-indices-design.md). Twelve recipes (momentum, steady
momentum, a leader blend; equal or cap weighted; free or sector-matched), chosen on 2008-2017,
judged on 2018 to 2026-12-24. Chosen: momentum, equal weight, sector-matched, but its IR against
SPY in the choosing years was only 0.04, so nothing stood out. Judged:

| Index | A year (SPY 13.8%, OEF 14.9%) | Months beating SPY | Years beating SPY | IR | Worst fall (SPY -34%) |
|---|---|---|---|---|---|
| RK27 | 14.2% | 52% | 33% | 0.16 | -48% |
| RK45 | 13.7% | 52% | 44% | 0.12 | -49% |
| RK99 | 11.6% | 55% | 33% | -0.03 | -40% |
| RK198 | 11.8% | 53% | 22% | -0.09 | -39% |
| RK279 | 10.8% | 47% | 11% | -0.25 | -38% |

All five fail, and none of the other 55 recipe-and-size pairs passes either. The best of them after
the fact (steady, cap-weighted, sector-matched RK45, IR 0.43; momentum, cap-weighted, free RK27,
IR 0.39, one year 51 points behind) were not chosen and must not be promoted from the test years.

Why: the average large cap made 10.2% a year against SPY's 13.8%, because a few giants drove the
S&P. The momentum picks beat that average by 0.6 to 4.0 points a year, but not reliably (t below 1),
and in 2020 they won big while 2021 gave it back. Bigger, equal-weight lists only move closer to the
average stock. 2018-2026 is now a seen period: a later round needs a live record to confirm it.

Data defects found: share counts are today's, so mis-sized companies need the trading filter in
barstore.rk.pool; Berkshire Hathaway is missing; 219 of 1,048 recent stock splits do not line up
with the price history (EMBJ, SPWR among live leads).

## 2026-12-24 — RK indices, round two: size did the work, picking took some away

Pre-registered (specs/2026-12-24-rk-indices-round-two-design.md): giants at market weight, worst 20%
left out, lean to leaders; share counts by quarter, domestic companies only, Berkshire added. The
rebuilt pool follows SPY (daily correlation 0.993). 14 candidates; chosen on 2008-2017: no lean, drop
losers, free sectors (IR 0.12). Judged 2018 to 2026-12-24, SPY 13.8% a year:

| Index | A year | Months ahead | Years ahead | IR SPY / OEF | Against the same number of largest companies |
|---|---|---|---|---|---|
| RK27 | 16.8% | 59% | 78% | 0.47 / 0.43 | -0.4 points (t -0.28) |
| RK45 | 15.9% | 60% | 78% | 0.40 / 0.29 | -0.4 (t -0.37) |
| RK99 | 14.7% | 56% | 67% | 0.23 / -0.08 | -0.7 (t -0.85) |
| RK198 | 14.1% | 58% | 56% | 0.12 / -0.29 | -0.7 (t -0.94) |
| RK279 | 14.0% | 56% | 56% | 0.10 / -0.30 | -0.6 (t -0.80) |

All five fail. No candidate at any size beat its no-picking control with t >= 2 (best t 0.31).

The controls did better: simply the 27 largest companies at market weight made 17.2% a year since
2018 (61% of months, 78% of years, IR 0.60 and 0.66 against OEF). But in 2008-2017 the same list made
8.5% against SPY's 8.6% (48% of months, half the years). That is the giants' era, not a skill, and
the controls were not eligible. Only a live record can say whether it continues.

## 2026-12-26 — Themes page; dividends were in today's shares, not as traded

`/themes` (`barstore.themes`, `scripts/precompute_themes.py`, nightly): 51 themes, 1999-2026, by the oldest US fund of each; industry stocks stand in before a fund existed (marked). Spec `docs/superpowers/specs/2026-12-26-themes-design.md`, fixed before results.
- Five best themes of a year, real funds: beat SPY 53% of the time over the next year, 50% over two, 48% over three; 29% lost money in the first year.
- 40 tests of early signs (`scripts/run_themes_study.py`): one passes. Themes whose fund's dollar volume fell most (3 months against the year before) trail the average theme by 3.9% over the next year, t -3.7. The mirror (volume up most) is +4.5%, t just under 3.
  Checked afterwards: holds with shares instead of dollars, other windows, and without any one group. Limits: against SPY neither end is dependable (t 0.9 and -1.6), it fades in funds over $5M a day (t 1.6 and -0.7), and the bottom group still rose 8.3% a year. It ranks themes; it is not a trade.
- Past return, nearness to the high, volatility and three-year reversal: no pass.
- Theme funds after launch: 64% behind SPY three years on, median 19 points, t -2.4.

**Dividend units.** The vendor states dividends in today's shares while prices are stored as traded, so adjusting one by the other was wrong around splits (OIH showed +125% for 2012). `splits.dividends_as_traded` puts them back; `fast_bars.tables(true_dividends=True)` uses it, off by default so finished studies repeat exactly.
The Screener had adjusted dividends for splits twice; fixed. Effect on earlier stock studies since 2013: 147 of 2.4 million stock-days off by more than 2%, so their verdicts are not reopened. `run_rk_bands.py` uses the corrected dividends and compares RK-LRG with SPMO as well.

**Stocks that doubled** (`scripts/run_doublers_study.py`, 2,794 stocks, 33 half-yearly checks 2009-2025, 12 months ahead): 3.3% doubled, 3.7% halved. Of 15 signs one meets the bar, at its edge: losing money (8.7% double, 10.4% halve; better average in 22 of 33 checks, the minimum).
Dollars traded doubled misses it by one check (9.5% double, 9.3% halve). Fallen 50%: 11.3% and 14.1%. Sales up 30% and speeding up, near the high or in a leading industry: no better than the average stock. The signs mark jumpy stocks, not winners.

**Impossible dividends.** About 55 of 162,000 dividends since 2007 are as large as the share price or larger (MCHB $1,168 on a $27 stock). `fast_bars.tables(true_dividends=True)` now counts a dividend over 25% of the price only if the price fell by half of it that day. A first run without this check marked "dollars doubled" as useful and
"already doubled" as disastrous; both were wrong. Live price adjustment (`BarStore.history`) still has both dividend problems: not changed, needs the user's OK.

**Vendor call counter.** EODHD's counter keeps yesterday's total until the first call after 00:00 UTC; `budget.used_today` reads an older date as zero (a load at 4:03 PM had refused to start).

## 2026-12-26 — RK-LRG, RK-MID, RK-SML (99/54/27): none of the nine passes

Spec `docs/superpowers/specs/2026-12-26-rk-bands-design.md`, `scripts/run_rk_bands.py`, 3,193 companies, 2009-2026, monthly. Pools follow their funds (0.997, 0.983, 0.975); the small pool runs 3.8 points a year ahead of IWM, over the 3-point limit, so no small index can pass.
| Index | A year | Fund | Ahead of its own pool (t) | Years ahead of the fund |
|---|---|---|---|---|
| RK-LRG-99 / 54 / 27 | 14.5 / 13.7 / 14.5% | SPY 14.3% | +0.1 (0.1) / -0.7 (-0.5) / 0.0 (0.1) | 50 / 39 / 56% |
| RK-MID-99 / 54 / 27 | 15.0 / 14.5 / 15.3% | MDY 12.5% | +1.8 (1.3) / +1.3 (0.9) / +2.2 (1.1) | 72 / 72 / 61% |
| RK-SML-99 / 54 / 27 | 17.9 / 18.5 / 19.6% | IWM 11.3% | +2.7 (1.6) / +3.3 (1.4) / +4.5 (1.7) | 89 / 83 / 67% (flattered) |
RK-LRG trails SPMO since October 2015 (17.1% a year) by 2.8 to 4.5 points. Closest single part: momentum alone in RK-LRG-27, 19.4% a year, 20.8% against SPMO's 17.1% since 2015, t 1.7 against its pool. The worst 99/54/27 lagged their pools everywhere (t -0.0 to -1.0) but still rose 7 to 13% a year: not shorts on their own.

## 2026-12-26 — Portfolio management page with the RK indices

`/portfolio` (`barstore.rk.portfolio`, `scripts/precompute_portfolio.py`, nightly): the nine RK indices against SPY, MDY and IWM, year by year, holdings, sectors, and the lowest-scoring stocks as the short side. The user asked for it knowing none passed; the page says so.
- Three versions of each are followed live from the close of 2026-12-24: four-part score, momentum only, lowest scores. Past months in `data/rk/live.parquet` are never rewritten (backed up nightly).
- Stocks are chosen at each month's last close by `run_rk_bands.Chooser`, the test's own code. Checked: choosing November 30 again gives all 27 lists and weights of the full run exactly.

## 2026-12-29 — Company values were months old; dividends in mixed shares; the morning plan

**Company values.** `ingest_fundamentals.py` downloaded each company's market value and ratios once (mostly August and September) and never again.
Of 3,509 companies compared, 1,654 were more than 10% out and 589 more than 25%. `fetch_fundamentals.py` now keeps the vendor's total value and ratios with
their date, and `refresh_company_values.py` moves them by the price every night, first in the pipeline (`barstore.company_values`). The vendor's total is
used, not shares x price, because it holds every share class (Alphabet, Dell). The weekly job now covers every listed company as far as the allowance goes; funds keep
the old job. In a full rehearsal the health check stayed ok and that night's one list, bigger shorts, dip buys and Daily Book did not change.

**Dividends.** `BarStore.history` now sets each dividend against the price in the shares of its day (`splits.true_actions`) and ignores impossible ones.
Doing only that would have been wrong for stocks that split after the first download: the vendor restates old dividends at a split and ours stayed as they were
(60 names, among them APH, CTVA, SOXX, AVB). `update_daily.restate_dividends` downloads them again after a split. Of 125 liquid names with a dividend and a recent split,
the past year's return changed by more than one point for 17.

**Morning plan.** `/plan`: at most three buys and three shorts, chosen from lists that already existed, by rules in
`docs/superpowers/specs/2026-12-29-morning-plan-design.md`. No new signal. Its own record starts with the picks of 2026-12-29; judge after 60 sessions.

## 2026-12-29 — What moved SPY, over any period

The "What moved SPY" page (`/spy`, under Global macro) takes 1 day to 1 year, year to date, last year (once stored) or any two dates (`MarketService.window`, `/api/market/window`).
Each day's contribution is multiplied by what a dollar in SPY had grown to by the evening before, so the parts add up to the compounded return; a plain sum of days does not.
Unexplained on December 29: under 0.05 points out to 6 months, -0.88 for the year to date, because weights before the first saved holdings (December 5, 2026) are worked back from that day's members.
Thirteen months are stored instead of twelve so that a full year and the year to date are always covered.

The page is now "What moved the indexes": SPY, QQQ, ONEQ (Nasdaq Composite), OEF, DIA, MDY and IWM, with the 30 best and 30 worst members (half the index each way for the Dow).
Holdings of all seven are saved every Sunday (`refresh_spy_holdings.py`); for the six new ones the first is December 29, 2026, so older weights are worked back from that day's members.
That leaves larger unexplained parts where membership changed (year to date about -4.5 points for QQQ, +6 for IWM); the page warns from 1 point up. Each stock's own return is unaffected.
Prices come from `fast_bars` in one read (seven funds in under 40 seconds, SPY alone took 84; SPY's stock returns identical). `market_map.clean_closes` drops days without a trade and undoes a split the stored
prices already include (LILA, LILAK). Of 261 extreme year-to-date movers, 257 agreed with the vendor's adjusted prices before that; ENVX is still off by 4 points and waits for the split repair.

"Today, live" (`MarketService.live`, `webapp/backend/live_quotes.py`, `/api/market/live`) runs the same calculation on Schwab's read-only real-time quotes: about 3,000 symbols in eight
requests (3 to 4 seconds), only while the page is open, shared by all funds for 45 seconds, nothing stored, no EODHD calls. Weights are last night's. After the bell, and for a day not stored yet, the
regular session's last price counts. Checked by hiding December 29 from a copy: all seven index returns equal to two decimals, sector contributions within 0.01 points, performers the same but for two small ONEQ stocks.
Without a login or before the first trade the page shows the last close and says why.

## 2026-12-30 — News trades before the open, and the names that keep moving an index

The user: the morning brief must turn news into trades, every morning, for buys and shorts. On Dec 30 the brief held seven cybersecurity stocks
and their headlines, but read each stock alone and called three of them "no story found".

**News trades** (`barstore.news_trades`, section `news_trades` of data/morning.json, first section of the Morning plan; spec
`docs/superpowers/specs/2026-12-30-news-trades-design.md`): groups moving together on one story, then single stocks on solid news. In at the
open, out at that day's close, written to `news_trades_log.parquet` before the open and scored each evening. The price-only test
(`scripts/run_news_trades_study.py`, 23,024 group moves since 2014): buys -0.00% and shorts +0.06% a day against SPY, t -0.1 and 1.2; over 5 sessions
-0.03% and -0.28%. Moving together alone is worth nothing. Single gaps without a group fell back slightly the same day (buying the up ones -0.19%, t -9.4).
Whether a story changes this was tested on 2027-01-01 (next paragraph).

**The story test (2027-01-01): no edge.** 1,200 random group moves from 2021 to 2026, 600 a side, headlines of up to five stocks each; 377 (31%) had a story by
the rules fixed beforehand. Average a day against SPY, in at the open:

| | days | same day's close | t | 5th close | t |
|---|---|---|---|---|---|
| buy, story | 149 | +0.14% | 0.5 | -0.60% | -0.7 |
| buy, no story | 310 | +0.13% | 0.8 | +0.09% | 0.1 |
| short, story | 163 | -0.50% | -2.2 | -0.07% | -0.1 |
| short, no story | 278 | +0.17% | 1.0 | +0.32% | 0.6 |

None of the eight passed (t 3, 4 of 5 periods). Shorts with a story did worse than shorts without one (-0.67 points the same day, t -2.4); with eight results looked at,
that may be luck, so it is not turned into a buy rule. Limits: the vendor had no headline at all for 20% of the stock days; some "stories" are general market headlines that several stocks
carry; the test takes every moving stock of a group at the opening price, the page at most three stocks of the strongest groups, chosen before the open. Single stocks on news of their
own were not part of it. The page now says "Tested, and no edge found"; the list stays and is scored every evening.

**Which stocks drove it** (`MarketService.drivers`, a tab on /spy), third version the same day. A table of 12 windows (6938ff9) was "awkward and
unreadable"; lists of what helped or hurt on 55% of days (c2a5fc9) hid the counts. What the user wants: pick an index and a period, then for every stock
the days up, the days down, its return and how much of the index's move it made. Nothing is filtered; the page says which of the ten largest
drivers also moved that way on more than half the days. `history_months` went from 13 to 25 for it. `scripts/run_persistence_study.py`, today's
S&P 500 members since 2014, 20 tests of stocks that kept one direction (5 windows, both sides, next 5 and 10 sessions): |t| 1.8 or less, so it
explains the index and predicts nothing.

## Today's move and "Why it's here" on the pages built before the open (2026-12-30)

Global macro, Industry view, Trending, News movers, Running now and the Morning brief keep their figures from before the open (the user: "keep it as
it is and just add today"). `/api/today-moves?page=` adds one live move a row (`webapp/backend/today_service.py`), asked for only while a page is on
screen, nothing stored. Schwab gives stocks, funds, volatility, US 5-, 10- and 30-year yields and 12 currency pairs; EODHD gives world indexes, coins
and four pairs, at most every ten minutes (19 calls). The dollar index is worked out from its six currencies. Foreign yields and the US 2-year and
3-month show this morning's figure; default insurance and bond spreads come out once a day and stay blank. The macro score stays the morning one.
Every ticker states the rule it met and the reason found. News movers takes the Trending page's reason where that page found one for the same session.
Later the same day: "Level" became "Last close" with a live "Price now" beside it (the user read yesterday's 9.06 for UNG as the current price), and the
ETF heatmap of coloured squares became a table of numbers, newest day first, with a total ("hard to read, just give the returns in numbers").
The ETF returns table also takes 2, 3 and 6 months, YTD, 1 and 2 years, and two dates (`MarketService.etfs`). Over 30 trading days it is a summary
instead of single days: return, against SPY, last month, days up, biggest fall, distance from the high, and a price line.
Specialized ETFs were added to it by area (config `market_map.areas`; the user: "this will help me find out which sectors are generating returns"),
with each area's plain average. Near twins (CIBR and HACK for BUG, SOXX for SMH) and funds trading under about $1M a day are left out.
Its headings stay in view while it scrolls, and 6M, YTD, 1Y, 3Y, 5Y and 10Y returns stand in every view (`etf_compare.parquet`): totals to the
last close, not a yearly rate. A fund that did not trade at the start of a period shows a dash.

## 2026-12-30 — Trading system page, step 1: trends in five windows and leads that show their checks
`/system`, built nightly by `scripts/precompute_system.py` (no API calls, ~25 s) from `barstore/trend.py` and `barstore/system/`. Plan: `docs/superpowers/plans/2026-12-30-trading-system-step1.md`.
- **Trend:** the user's four rules at 1, 2, 3, 6 and 12 months for 1,875 stocks, their industries and the themes, plus an age (emerging, established, stretched, resting, fading).
- **Leads:** the leader dip (buys, first day only, written to `system_log.parquet` before it trades, entered at the next open; it was tested at the next close) and the Daily Book's
  five strongest each way, with every signal's value and score (`book/parts.parquet`). Both are on trial. What speaks against a trade is listed and decides nothing yet.
- **Takeovers:** ten sessions without a move of 0.6% means the price is held by an agreed deal. Such stocks no longer reach the leads or the Morning plan (CCC, bought at $7.75, was a pick at $7.74 for Dec 31).
- **The 40 strategies** of the user's notes are listed by kind of trader with where each stands. Nothing else was removed or changed.

## 2026-12-30 — Trading system, step 2: 103 strategies with rules, one batch test, market state, two more lead sources
The user's second notes (41 to 100) are saved word for word (`docs/research/2026-12-30-user-strategy-notes-2.md`). `barstore/system/library.py` holds all 100 plus three of ours: when it
fits, entry, exit, why it could work, where it stands. Exits of 41 to 100 and all three of ours are ours.
- **Batch test** (`docs/research/code/library_round1.py`; rules and bar committed in efe1a0f before the first run; two crashes fixed after it, no rule touched). 22 strategies, 40 sides, $5+ and
  $20M+ a day, 2014 to 2026, next close to close. **0 of 40 passed** (ahead of the average stock in both periods, t >= 3). Best: shorting weak stocks in a strong market t 2.8, leaders of leading
  industries t 2.2, news tone against price (short) t 2.0. Full table: `barstore/system/results.json`, tab "Test results".
- **2003 to 2013, used once for the two best price rules:** both fell to +0.2 points (t 0.1); the short lost 1.5% a trade. That span is no longer unseen for these two.
- **Combined score** of nine published signals, equal weights (`combined_score.py`, also fixed first): buys minus shorts -0.03% a month over 286 months, t -0.1. With SPY under its 200-day average the
  lowest tenth rose 3% a month. The short warning on the cards now says this; the old one, that a falling market helps shorts, was wrong for beaten-down stocks.
- **Eleven market-level rules** (`market_signals.py`): none separates SPY's next 21 sessions (best |t| 1.2). VIX above its three-month version goes with twice the swings, low gamma with 20% against 14%.
- **Market state** (`system/regime.py`): 12 readings, descriptive. "Fits this market" follows the notes, not a test.
- **Sector leaders** (number 22) goes on trial: month end, 21 sessions, only with SPY above its 200-day average. That gate was added after seeing the results. Not proven.
- **Jump fade** (number 74) goes on trial as the page's rule-based short: 10%+ jump, no story, no earnings, $20M+, 21 sessions, the setup that passed on 2026-12-25 (+1.3 points against SPY, 59%, t 3.1).
  The frozen one-list rule is unchanged. Value, quality and share-count entries in the older strategy library no longer say the data is missing.
- **First Jump fade picks, checked by hand the same evening:** CYPH, ARQQ, AVPT and BB counted as "no story", but web reports tie AVPT, BB and ARQQ to a rally in cybersecurity and quantum stocks and CYPH to a
  rise in Zcash. The rule was tested on our feed, so the picks stay in the log. To test next: does the fade still work when the whole industry jumped the same day?

## 2026-12-30 — Waves: the user's definition made exact, a map of every stock, and honest odds
The user's notes are saved word for word (`docs/research/2026-12-30-user-wave-notes.md`). `barstore/waves.py`: the abnormal move (daily returns less beta x SPY) over its normal swing for that length, 2 or more, with a
path 1.5 times as direct as a random walk, in five lengths from 5 to 750 sessions. The look-back with the largest significance gives start, length and size. Eleven stages from the notes that prices can show.
- **Test** (`docs/research/code/wave_states.py`, fixed in 14bd8a4 before the first run): 13 kinds of wave, both ways, 20/40/60 sessions, 2014 to 2026. **0 of 78 passed.** Best: shorting tired and resting long down waves,
  t 2.1 to 2.2, but those shorts lost money outright. Aligned waves in three lengths lagged by 0.9 points. So stages describe and never make a lead.
- **Odds** (`wave_odds.py`): the 40-session range from past outcomes scaled to the stock's own swings, fitted on 2014 to 2020, checked on 2021 to 2026: 79% inside the 80% range. The first version overstated +20% for wild
  stocks (36% said, 21% was); the spread is now pulled to the middle by a power fitted on the early years. Still off for the wildest: -10% said 32%, was 51%. Splitting by stage did not improve them, so they are not split.
- **Driver:** earnings days and the average move of the stock's industry or theme over the same days. News, policy and positioning drivers are not read yet.
- Page: tab "Waves" on `/system`, `scripts/precompute_waves.py` nightly after the trading system (17 s, no API calls). The older "wave" on "What is trending" (a third of a group in a strong trend) is unchanged.
- Not built: micro and intraday waves (no minute prices for the whole market), the 12 scores, pattern discovery, alerts.

## 2026-12-30 — One stock through every test (PANW), and riding waves until they break
`docs/research/code/one_stock.py PANW`. The user asked how PANW "failed": it was never judged alone. Bought 40 sessions at the first day of each medium wave up since 2014: 14 finished, 9 gained, +10.4% on average, but +1.2% without the
two of 2026. Shorted in its down waves: 2 of 12 gained, -10.1%. The same rule on every stock: 13,172 waves, +1.7%, 0.2 points behind the average stock (t -0.5). Leaving at a close under the 50-day average instead (fixed before the run) did not
help: 13,366 waves, +1.3%, 40% gained, 0.2 behind. So holding time is not what hides an edge in the plain wave rule. The user wants every strategy implemented and shown, passed or not.

## 2026-12-30 — Audit of the batch test (the user: "your tests have some problems")
`docs/research/code/audit_round1.py`, all 40 rules. **Faults found:** a stock picked again at the next month end was mostly skipped (Sector leaders: 5,764 trades, should be 7,646), and the average stock was rebalanced
daily, which flattered it by 0.02 points over 21 sessions and 0.1 over 63. Entry at the open and trades that ended early made little difference. **No verdict changes:** best t 2.6 after the fixes. Sector leaders become +2.0% a trade, 1.0 ahead (t 2.1).
**The larger problem is the bar.** The middle rule needs an edge of 1.4 points a trade to reach t 3. Of 60 random rules, none passed; with 0.5, 1 and 2 points planted, 78%, 100% and 100% passed, but those were 40-stock monthly
portfolios, steadier than most real rules. So "no edge" often means "cannot tell". Results must separate: works, too uncertain to tell, and does not work.

## 2026-12-30 — Every strategy on one page, one measuring module, and new words for where a strategy stands
The user wants every strategy implemented and visible whatever its result, and the existing ones retested in a better engine before any new one is tested.
- **Rules** are in `system/detectors.py` (22 baseline strategies; identical to round 1 on every stock and day, 40 of 40 sides). **Measuring** is only in `system/measure.py`: monthly picks renewed, the average stock held as long, last price for stocks that stop trading.
- **Baseline tests:** the corrected table replaces the first on the page; the first run is kept word for word in `results.json` (`first_run`) and can be shown. 28 sides inconclusive, 12 rejected in this version.
- **Words:** hypothesis, research candidate, conditional edge, promising, under validation, historically validated, forward validated, rejected in the tested version, inconclusive, suspended, missing data. Rejected only when a lead of 0.5 points a trade is ruled out at 2 standard errors
  and, for a strategy, on every side it has. The four that make leads are under validation.
- **Hypotheses:** 23 daily rules (`detectors.NEW`) were committed in 3c00d76 and then **measured once on 2014 to 2026, before the decision to wait reached this work**. Their results are not on the page or in the files and no rule was changed after. Whoever tests them must count that look: those years are not unseen for these rules.
- **Sector leaders as it runs** (S&P above its 200-day average): 0.6 points ahead since 2014, but 0.2 behind since 2021. Without the filter 1.0 ahead. The filter stays until the user decides; the page says this.
- Nightly: `scripts/precompute_strategies.py` after the waves, no API calls. Page: tab "Every strategy" (by strategy or by stock).
- **No daily list:** 4, 13, 15, 16 (one-minute history for 46 stocks only), 75 (headlines not sorted by meaning), 100 (needs signals that hold up), and those marked missing data.

## 2026-12-30 — Phase 1 of the user's blueprint: the testing is corrected
Full report: `docs/PHASE_1_REPORT.md`. The user's 16 phases (`docs/research/2026-12-30-user-system-blueprint.md`) set the order of work.
- **Dead companies** were missing altogether (1,794 of 4,786 tested stocks since 2012). They are in `data/delisted/` and, merged, in `data/testset/`; every test from now on reads the test set, never the live store alone.
- **Dates:** `lab/testset.py` `public_day` and `believable_reports`; `detectors.Data(as_first_tested=True)` repeats round 1.
- **Engine:** `lab/engine.py`, next open, stops during the day, costs by liquidity, 1% a year to borrow. The 14 checks are `tests/test_lab_engine.py`.
- **The 40 rules again, unchanged:** 1 promising (14 short: +0.9% after costs, 1.1 ahead, t 2.5, but it lost on 2003 to 2013), 21 inconclusive, 18 rejected. 25 buy, the user's trend pullback: -0.15% after costs.

## 2026-12-30 — Phase 1 closed with open items

The user reviewed Phase 1, found it incomplete, and later asked to wrap it up, set trading costs aside and note what is left. Report and open list: `docs/PHASE_1_REPORT.md`.
- **One engine** (`src/barstore/lab/engine.py`) follows every daily trade; `docs/ENGINES.md` lists who uses it. A test fails if another file starts checking stops itself.
- **One set of figures:** `src/barstore/system/results.json`. The strategy notes and both tabs read it.
- **No verdict without data:** `src/barstore/system/coverage.py` decides which years a strategy may be judged on.
- **Every test is written down** in `docs/research/experiments.jsonl`; a second look at 2003 to 2013 is refused.
- Track record: 1,142 of 11,951 leads change, mostly because the open had passed the stop. The average goes from -3.7% to -4.0%. Morning plan and practice results are unchanged.

## 2026-12-30 — Phase 2, first version
Report: `docs/PHASE_2_REPORT.md`.
- **Database:** `src/barstore/opportunity/` (`features.py`, `outcomes.py`, `store.py`), in `data/opportunity/`. Rebuilt every Sunday; the journal and the evening snapshots there are never rebuilt.
- **Doubt is kept, not guessed:** a price record without proof is marked (`lab/doubts.py`) and outcomes that depend on it are left out.
- **Big moves:** the buy profile failed on 2021 to 2026 and there is no short profile, so the study makes no leads.
- **Candidates** come only from rules graded promising or inconclusive that made money after costs and beat the average stock. Five names a rule, the most traded.
- **Journal:** rows are only added. "My Ideas" is left out, as the user asked before.
- **Statements in another currency** are never set against a dollar price (`detectors.Data.of_value`).

## 2026-12-31 — Phase 3: ranked opportunities shown as research candidates, not as trades

**Evidence.** 48 setups after costs: none ahead of the average stock in both periods, 36 behind in both. The rank did not sort in 2021 to 2026. The ignition score did (62% to 75% of pairs), without a profit. Details: `docs/PHASE_3_REPORT.md`.
**Verdict.** The stages and the ignition score describe; nothing here is a proven trade.
**Change.** Setups behind in both periods are journaled and not shown. The rest carry "not proven". Equal weights in the rank, because no fitted weight would have held. The Daily Book's record now says it does not survive our assumed costs.

## 2026-12-31 — Phase 2 corrected after the user's review
Report: `docs/PHASE_2_REPORT.md`.
- **A record that stops proves nothing.** `lab/endings.py` gives each one a kind; only confirmed or vendor-listed endings close a trade at the last price. The rest have no outcome.
- **Never join by row order.** Features and outcomes meet on `sid` and date (`opportunity/store.py join`), or the read fails.
- **An evening is cut off at that evening**, also when it is worked out later. Its table is written once.
- **Everybody considered is written down**, taken or not (`considered.parquet`, rows only added).
- **Potential and direction are two questions** (`opportunity/waves.py`). We can answer the first, not yet the second.
- The frozen short rule and the Sector leaders market filter stay as they are, although the stop and the filter cost points.

## 2027-01-01 — Phase 4: no reliable edge; the Daily Book does not survive as an account

**Evidence.** `docs/PHASE_4_REPORT.md`, rules in `docs/research/2027-01-01-phase-4-rules.md`. 1,951 strategy and condition combinations: 34 found, 0 confirmed, 21 to 35 found by luck. Ten hypotheses: none supported. Daily Book after costs: at most +2.4% a year to 2021; its later gains are shorts of stocks under $20M a day at an assumed 3% to borrow.
**Verdict.** Potential, size, a better price first and depth of the fall can be ranked. Direction cannot. No order of the leads is proven.
**Change.** Nothing in the lead rules. Ranked opportunities show the six answers, similar cases, conditions and simple rankings, and say when a setup lost money in the past (those come last). Plans and facts are frozen each evening (`plans.parquet`, `evenings.jsonl`), first results are kept (`outcomes.parquet`). The Daily Book runs as a paper account (`book/scores_live.parquet`).
**Do not.** Choose "a 21st a day" because 2022 to 2026 looks good: it was the best of 13 to 2021 with a range from -13% to +21% a year, and it fails at realistic borrowing costs.
**Mistake to remember.** Two strategies "agreeing in the same week" counted signals after the entry and made 161 pairs look good. Agreement counts only when it was known at the entry (tested).

## 2027-01-01 — Phase 4.1: seven faults repaired, conclusions kept, Daily Book worse than shown

Evidence: `docs/PHASE_4_1_REPORT.md`. Ten repairs, 18 tests that fail on the old code, all studies run again. Daily Book since 2022: +39.9% a year before, +17.5% after, wiped out in five of nine tests; the old code had cut off real jumps (SMX, November to December 2025).
Verdict: no reliable edge, as before. Change: whole strategies can now be graded; limits hold at the fill; unknown labels count nowhere; one file for costs and borrowing (`lab/execution.py`).

## 2027-01-01 — Phase 5: predictions shown under observation, not as leads

Evidence: `docs/PHASE_5_REPORT.md`. Fifteen factors, three models, five horizons, learned only on earlier years. 0 of 8 hypotheses hold; no list makes money after costs in both periods.
Verdict: movement and downside can be predicted, leaders hardly. Change: no complex model (learned weights did not beat a plain average); the page abstains until a list is supported; lists, plain rules and chance are followed every evening from here on.

## 2027-01-01 — Phase 5.1: eight faults repaired, no earlier conclusion changed

Evidence: `docs/PHASE_5_1_REPORT.md`. 15 tests that fail on the old code. Limits cut the largest name from as much as 39% of an account to under 10%, sectors to about a third.
Verdict: no score makes money with buys and shorts together in both periods. Buying the strongest stocks of the last months did, mostly with the market.
Change: a cohort settles stock by stock; buys and shorts are ranked apart; all five horizons everywhere; first-written results are never replaced, later ones get a version.

## 2027-01-01 — Phase 6: an opportunity board whose classes cannot be talked up

Evidence: `docs/PHASE_6_REPORT.md`, rules in `docs/research/2027-01-01-phase-5-1-and-6-rules.md`. Four engines, 12 hypotheses, none holds. Engines that agree did no better than engines that do not. Catalyst repricing was the only one that added to the others in both periods.
Verdict: no validated candidate. With its plan every short category lost in both periods; nine of 13 buy categories made money, all of them less than the average stock since 2021.
Change: the board uses the plain average of the engines, because the learned one did not earn its place. A lead becomes "validated" only when its past gain is beyond luck and 20 finished evenings of its forward test agree.
**Do not.** Read "4 of 4 engines" as a better chance. It was tested and is not one.

## 2027-01-01 — Phase 6.1: six faults repaired, one conclusion weaker

Evidence: `docs/PHASE_6_1_REPORT.md`. Report dates nobody knew are out of the past; halted stocks have no invented price; limits hold at the fill; evidence belongs to one exact strategy; an idea counts once.
Verdict: no conclusion turned around. Four of 12 buy categories made money in both periods, not nine of 13; every short category lost.

## 2027-01-01 — Phase 7: the plan in use stays; 1 of 16 hypotheses holds

Evidence: `docs/PHASE_7_REPORT.md`, rules in `docs/research/2027-01-01-phase-6-1-and-7-rules.md`. 22 plans on the same 669,764 opportunities, four sizes, waves, breakouts, reports, momentum accounts.
Verdict: no entry, stop or exit beat the plan in use beyond luck. Waiting for an entry missed more than it saved for buys. Compression says how far a stock may move, not which way.
Change: every new opportunity is written down with its order and nine shadow plans before the open. A first run of the momentum account was wrong and was withdrawn.
**Do not.** Read "strengthening" or "ready" as a better chance. It was measured and is not one.

## 2027-01-01 — Phase 7.1: no result without a trusted price, no conclusion changed

Evidence: `docs/PHASE_7_1_REPORT.md`. 1,339 exits at doubtful prices removed; 103 of 640 account results moved by more than a point a year, none from gain to loss or back.
Change: paper accounts are an account book that is only added to; "validated" needs ten checks, among them 60 finished evenings and 100 trades; the first order of an idea stays as written.
**Do not.** Read a short account that lost less after the correction as better. Its money was tied up, not earning.

## 2027-01-01 — Phase 8: market states describe, they do not choose; 0 of 16 hypotheses hold

Evidence: `docs/PHASE_8_REPORT.md`, rules in `docs/research/2027-01-01-phase-7-1-and-8-rules.md`. 24 strategies in every market, group and stock state, five kinds of turn, breakouts, learned waves, six momentum accounts.
Verdict: no state made a strategy better beyond luck. Momentum as it is earned more than every version with conditions. Waves can be forecast in size, hardly in direction.
Change: states, warnings and the reason for a rank are on the board; ranks use only evidence, readiness and engines. Study results are kept only when two runs agree in every byte, because three of about 180 runs went wrong for a cause not found.
**Do not.** Switch strategies by market state, or read the nine good-looking combinations as findings. They were picked after the fact.

## 2027-01-01 — Phase 8.1: books that survive a stop, waves judged only by what was seen

Evidence: `docs/PHASE_8_1_REPORT.md`. Up to about 2,000 formations for each period and holding time had been called failures without having been seen to fail, mostly because they could not be bought.
Verdict: no conclusion of Phase 8 changes; precision of the learned lists moves by at most 0.2 points.
Change: an evening counts only once its line is in the log; the best ranks are always shown; records count only for their own versions (`trade/versions.py`); **no strategy is called validated by the program**.
**Do not.** Take two equal runs for a right method. They only show that the run can be repeated.

## 2027-01-01 — Phase 9: a better built portfolio did not earn more; 1 of 13 hypotheses holds

Evidence: `docs/PHASE_9_REPORT.md`, rules in `docs/research/2027-01-01-phase-8-1-and-9-rules.md`.
Verdict: cutting momentum by its own swings did harm; limits on sectors and beta cut falls, much of it by holding cash; the index hedge cost more than it gave; matched shorts stay open, for lack of partners. Wave facts forecast the size of a move better (21 sessions), and nothing made money from it.
Change: every lead says how it fits its account; the accounts have risk, stress and old sell-offs; five frozen accounts are followed forward and judged from 60 evenings.
**Do not.** Read a smaller fall as a better portfolio without comparing it with the same rules at the same average size.

## 2027-01-02 — Volume and share counts were wrong before splits: results of Phases 1 to 9 corrected

Evidence: `docs/PHASE_9_1_REPORT.md`. The vendor restates old volume and share counts for later splits, but not old prices; we multiplied the two. Later winners looked larger, later failures smaller.
Verdict: no conclusion turns around, and most good news got smaller. Momentum since 2021: 14.1% a year, not 16.9%; S&P 500 13.4%. Pullback buys for 5 sessions no longer made money in both periods and leave the paper accounts. Phase 9: 2 of 13 hold instead of 1, both about the size of moves.
Change: `lab/volume.py` is the only way from volume to dollars. Not repeated: Phases 2 to 4, the Daily Book's account, the practice short lists; their evidence says so.
**Do not.** Multiply a vendor's volume or share count by a price before asking whether both are of the same kind of share.

## 2027-01-02 — Phase 9.1: the forward record holds only what was decided in time, and a test counts only for its own plan

Evidence: `docs/PHASE_9_1_REPORT.md`, sections 2 to 4.
Change: missed evenings stay missed; the clock is read at each writing; twelve parts of a plan must be equal before a test counts; borrowing is a guess and unknown is never treated as available; the program never says live or validated.
**Do not.** Fill a missed evening afterwards, or quote a test of a similar plan as evidence.

## 2027-01-02 — Phase 10: one register; 1 of 13 hypotheses holds, about size

Evidence: `docs/PHASE_10_REPORT.md`, rules in `docs/research/2027-01-02-phase-10-rules.md`.
Verdict: sales growth that changes pace announces large moves beyond the usual swings, not their side. The order of the board picks no better opportunities than taking all. Contribution to the index, its persistence and speed tell nothing beyond size, momentum and strength. More facts made the lists of early waves less precise. Options: not tested, five evenings.
Change: every module's output goes into one register with identity, plan, evidence and history; no total score.
**Do not.** Add the new facts to the ranking, or read a likely large move as a buy.

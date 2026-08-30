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

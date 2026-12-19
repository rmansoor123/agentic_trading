# Market View: macro data, breadth, industries, and the leaders signal family

Date: 2026-12-19. Status: approved by the user ("yes go ahead with step 1 and the lab").

The system had no top-down view: its only macro input was SPY vs its 50-day average (a
conviction term). This adds (A) point-in-time macro, breadth and industry data, (B) a lab
that measures which of them predicted the market and industry returns, and (C) a family of
"market leader" stock signals the signal lab never tested — prompted by LSCC and ANT, which
rose while the market fell (LSCC +28% while SPY fell 9.4%, 2026-11-11 to 12-15) and which
the system shorted (LSCC, 10-30 day bucket, 2026-12-16).

Everything below is fixed **before** any result is seen. Deterministic; no LLM in any path.

## A. Data

### A1. Macro series — `data/macro/series.parquet` (series, date, value, available, source)

| id | what | primary source | fallback | release lag used |
|---|---|---|---|---|
| VIX | CBOE VIX close | FRED VIXCLS | EODHD VIX.INDX | 1 session |
| UST10Y | 10-year Treasury yield | FRED DGS10 | EODHD US10Y.GBOND | 1 session |
| UST2Y | 2-year yield | FRED DGS2 | EODHD US2Y.GBOND (2012+) | 1 session |
| UST3M | 3-month yield | FRED DTB3 | EODHD US3M.GBOND | 1 session |
| CURVE_10Y3M | 10y minus 3m | FRED T10Y3M | derived UST10Y − UST3M | 1 session |
| HY_OAS | high-yield spread | FRED BAMLH0A0HYM2 | — | 1 session |
| IG_OAS | investment-grade spread | FRED BAMLC0A0CM | — | 1 session |
| BAA_SPREAD | Moody's Baa − 10y | FRED BAA10Y | — | 1 session |
| DOLLAR | broad dollar | FRED DTWEXBGS | EODHD DXY.INDX (stored as DXY) | 7 days (weekly H.10 release) |
| OIL | WTI spot | FRED DCOILWTICO | — | 7 days (EIA weekly) |
| BREAKEVEN_10Y | 10y breakeven inflation | FRED T10YIE | — | 1 session |
| NFCI | Chicago Fed financial conditions | FRED NFCI (week ending Fri) | — | released Wed → observation + 5 days |
| CLAIMS | initial jobless claims | FRED ICSA (week ending Sat) | — | released Thu → observation + 5 days |

`available` is the first date the value may be used by a decision made at that date's close.
A daily value dated d becomes usable at the next session (d + 1 session); weekly values from
their release date. A series fetched from the fallback carries `source = eodhd`. FRED is read
through the keyless CSV endpoint, or the official API when `FRED_API_KEY` is set in `.env`.
Updates are nightly (whole-series refetch — a few KB each); a failure never fails the EOD
pipeline.

Credit from traded prices, always available from our own bars: HYG/IEF ratio (2007+),
LQD/IEF (2002+) — `CREDIT_HYG_IEF`, `CREDIT_LQD_IEF` in the breadth/market file.

### A2. Breadth — `data/macro/breadth.parquet` (date, n, pct_above_50, pct_above_200, new_highs, new_lows, nh_nl, advancers, decliners, ad_ratio)

Eligible each day: common stocks, raw close ≥ $5, 20-day mean raw dollar volume ≥ $1M (the
signal lab's own gate). Moving averages and 52-week highs/lows on split- and
dividend-adjusted closes, so a split is never read as a crash. Built from 1990.

### A3. Industries — `data/macro/industries.parquet` (level, group, date, n, ret_ew, ret_cw, index_ew, index_cw)

Equal-weight and cap-weight daily return indexes for every sector and industry in
`securities.parquet` with ≥ 5 eligible members that day. Cap weight = previous day's
point-in-time market cap (split-basis close × current shares, the lab's definition).
Membership uses today's classification (the only one stored). Sector ETFs (XLB … XLY, SMH,
IGV, KRE, XBI) are read straight from bars when needed.

## B. Macro and industry lab — `scripts/run_macro_lab.py` → `data/macro/runs/<date>.md`

Train 2000-01-01 … 2015-12-31; test 2016-01-01 … today. Nothing about the test period is used
to choose anything.

### B1. Macro inputs (value at each session, point-in-time) and declared orientation for the
market's forward return. Each is standardised with a trailing 756-session z-score (min 252),
clipped to ±3.

| input | definition | orientation |
|---|---|---|
| trend | SPY close / 200-day mean − 1 | + |
| breadth_50 | % above 50-day mean | + |
| breadth_200 | % above 200-day mean | + |
| nh_nl | 10-day mean of (new highs − new lows) / n | + |
| vix_level | VIX | + (fear premium) |
| vix_change | VIX 21-session change | − |
| credit_level | HY_OAS (BAA_SPREAD when HY_OAS absent) | + (spread premium) |
| credit_change | 21-session change of the same | − |
| credit_etf | 63-session change of log(HYG/IEF) | + |
| curve | CURVE_10Y3M | + |
| rates_10y_change | UST10Y 63-session change | − |
| rates_2y_change | UST2Y 63-session change | − |
| dollar_change | 63-session log change of DOLLAR (DXY fallback) | − |
| oil_change | 63-session log change of OIL | − |
| nfci | NFCI level | − |
| claims_change | log(4-week mean / 26-week mean) of CLAIMS | − |
| breakeven_change | 63-session change of BREAKEVEN_10Y | + |

Targets: SPY, QQQ, IWM forward 5 / 21 / 63-session returns, entered at the next open (the
lab's convention). Test statistic: timing return `x_t = orientation × z_t × fwd_h(t)`; t is the
lab's `pass_t` (Newey-West, lag 3h, small-sample shrink). Reported for train and test.

**Composite (pre-registered rule):** inputs whose TRAIN t ≥ 2.0 on SPY at 21 sessions (with
the declared sign) enter the composite as the equal-weight mean of their oriented z. If none
qualify, the composite is the mean of all oriented inputs. Regime: composite ≥ +0.5 risk-on,
≤ −0.5 risk-off, else neutral. Reported on the test period: timing t of the composite, and the
empirical odds that SPY is up over 5/21/63 sessions in each regime, with counts.

### B2. Industry rotation

An industry panel (one row per industry per date, equal-weight index) is scored with the
stock lab's own legs and pass bar (`evaluate_signal`): top fifth of industries vs the mean
industry, buckets 4 (21 sessions) and 5 (63). Signals, orientation +1:

- ind_mom_3_1, ind_mom_6_1, ind_mom_12_1: index return t−63/126/252 … t−21
- ind_breadth: % of members above their 50-day mean
- ind_macro_fit: Σ_k β_k × z(Δ_k), k ∈ {10y yield change, oil log change, dollar log change};
  β from a trailing 252-session regression of the industry's daily return on the factor's
  daily change; Δ_k the factor's trailing 63-session change.

Verdict reported for the full sample and separately for the test period.

## C. Leaders signal family (stock signal lab, family `leaders`, orientation +1)

| signal | column | definition |
|---|---|---|
| momentum_12_1 | mom_12_1 | close[t−21] / close[t−252] − 1 |
| momentum_6_1 | mom_6_1 | close[t−21] / close[t−126] − 1 |
| rs_vs_spy_63 | rs_spy_63 | 63-session return − SPY's |
| rs_vs_spy_126 | rs_spy_126 | 126-session return − SPY's |
| rs_vs_industry_63 | rs_ind_63 | 63-session return − its industry index's (A3, equal weight) |
| rs_line_high | rs_line_high | (close/SPY) / max over 252 sessions of (close/SPY) |
| leader_in_drawdown | leader_dd | close / 252-session high, only on dates SPY is ≥ 5% below its 252-session high (NaN otherwise) |
| down_day_resilience_20 | resil_20 | mean of (r − β·m) over SPY-down sessions in the last 20 (≥ 5 such days) |
| down_day_resilience_60 | resil_60 | same over 60 sessions (≥ 15 such days); β = 63-session beta |
| new_listing_momentum | new_listing_ret | close / first stored close − 1, for listings 21–125 sessions old |

Notes fixed in advance: within one date, rs_vs_spy ranks exactly like the raw 63/126-day
return (SPY is the same for every stock); kept because that return has never been tested,
and the redundancy rule removes it if it duplicates another passing signal. New listings
(< 260 sessions of history) are otherwise dropped by the panel builder; when
`new_listing_ret` is requested, their rows are added with only that column (every other
signal NaN), and the per-date winsorising bounds are computed from the established rows only,
so no other signal's result changes.

Evaluated in both universes (all, large ≥ $2B) by the normal weekly run; results reported
for buckets 3-6.

### C2. Leader filter on the reversal shorts

For each currently passing short signal in each universe: the short leg (bottom fifth vs
mean) recomputed after removing names that are leaders that day — `leader_dd ≥ 0.95` or
`rs_spy_63` in the top decile. Report mean, t, up/down means before and after. A filter is
recommended only if it raises t in both universes.

## Outputs and wiring

- Nightly (pipeline.sh, non-fatal): `update_macro.py` (series refetch + breadth/industry
  incremental rebuild of the last 260 sessions).
- Weekly (run_weekly.sh, before the signal lab): full rebuild, then `run_macro_lab.py`.
- `data/macro/regime.parquet`: daily composite and regime label for later use by the
  Market View panel, conviction and the Daily Book (not wired in this step).

## Amendments made while building (before any lab result was read)

- **FRED blocked.** On 2026-12-19 FRED's keyless CSV endpoint answered 403 / timed out for
  this machine after the first two series. The updater now stops asking FRED for the rest of
  a run once it blocks (no 10-minute hangs) and uses the EODHD fallback where one exists;
  CURVE_10Y3M is derived from UST10Y − UST3M when FRED has none. Until FRED answers (or a
  free FRED_API_KEY is added), HY_OAS, IG_OAS, BAA_SPREAD, BREAKEVEN_10Y, NFCI and CLAIMS
  are absent and their inputs are reported as "no data". DOLLAR and OIL were stored from the
  two FRED downloads that succeeded.
- **Dollar input** uses the ICE dollar index (EODHD DXY, 1980+) whenever the broad dollar
  (FRED, 2006+) does not cover the training start — never a splice of the two.
- **Credit from prices** (HYG/IEF) is computed in the lab from bars, not stored in the
  breadth file.
- **Member returns are clipped to [−50%, +100%]** before entering an industry index: one
  unrecorded reverse split (+3,700% in a Food Distribution name, 2026-09-02) otherwise
  dominates an equal-weight index.
- **Industry forward returns** enter at the next session's close (an index has no open).

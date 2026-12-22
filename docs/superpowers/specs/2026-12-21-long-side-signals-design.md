# Long-side signals — pre-registration (2026-12-21)

**Why.** The signal lab passes ~20 short signals and no long signal. The obvious single
long screens are already in the catalog and fail (best: insider_buying_30d t 2.55,
bands_tight_vs_history t 2.72; near_52w_high, deep_pullback, leader_in_drawdown,
momentum all short of the bar). This round tests NEW long ideas from data we already
hold — earnings history, FINRA short interest, industry momentum — and simple
combinations of the user's styles (oversold, breakouts, momentum) with a strength filter.

**Rules (fixed before any result).**
* Same machinery and pass bar as the signal lab: quintile legs vs the average ranked
  stock, buckets 2–7 at their main horizons with robustness horizons, Newey–West t ≥ 3,
  ≥ 4/5 periods positive, positive in up and down markets, 13 years. Both legs are
  scored (a candidate may pass short), but the question is the long leg.
* Universes: all stocks and large caps ($2B+), as the lab.
* Orientation is declared here and never flipped after results.
* A candidate that passes enters the weekly lab catalog (and so Horizons and the conviction
  score) in a follow-up; nothing changes the live book or leads in this round.
* Data point-in-time: earnings from their `avail` session (lab rule), short interest from
  `available_from`, industry momentum from the 6-1 month window ending 21 sessions ago.

## Candidates (9)

| # | Name | Definition | Orientation | Source |
|---|---|---|---|---|
| 1 | sue_yoy | (EPS − EPS four reports earlier) / std of that change over the prior 8 reports (≥ 4); carried 95 days | +1 | Foster, Olsen & Shevlin 1984; Bernard & Thomas 1989 |
| 2 | beat_streak | consecutive reports with actual > estimate up to the latest (0 if the latest missed, capped at 8); carried 95 days | +1 | Loh & Warachka 2012 |
| 3 | short_interest_change | log(short interest / previous settlement's), latest available; NaN across a split | −1 | Rising short interest predicts weakness (Asquith, Pathak & Ritter 2005) |
| 4 | days_to_cover | FINRA days to cover, latest available | −1 | Hong, Li, Ni, Scheinkman & Yan 2016 |
| 5 | dip_in_strong_industry | mean of the date's percentile ranks of −ret_5d and ind_mom_6_1 | +1 | short-term reversal × industry momentum (Moskowitz & Grinblatt 1999) |
| 6 | high_in_strong_industry | mean percentile rank of pct_52w and ind_mom_6_1 | +1 | 52-week-high anchoring × industry momentum |
| 7 | insider_buy_after_drop | drawdown_from_high among names with ≥ 1 insider buyer in 90 days (NaN otherwise) | −1 (deeper drop ranks higher) | insiders buying weakness (Lakonishok & Lee 2001) |
| 8 | beat_and_oversold | −ret_5d among names whose latest report beat (eps_surprise > 0) | +1 | drift × short-term reversal |
| 9 | quiet_strength | mean percentile rank of rs_vs_spy_126 and −vol_percentile | +1 | momentum with low volatility (user: momentum, low-risk entries) |

9 candidates × 6 buckets × 2 sides × 2 universes = 216 tests.

## Output

`scripts/run_long_lab.py` → `data/lab/runs/<date>_long.md` / `.parquet` and
`data/lab_large/runs/<date>_long.*`. No API calls.

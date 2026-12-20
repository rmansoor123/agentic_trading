# Free flow sources — design (2026-12-19)

**Status:** user decision 2026-12-19: "start with free sources first"; no trading-account
data sources (see §1).

## 1. Brokerage accounts — not used (user decision 2026-12-19)

The user prefers data sources that are not their trading accounts. No brokerage API
(Schwab or any other) is connected; a Schwab client drafted earlier was deleted before
merge, never configured and never called. Options data, when wanted, comes from a
market-data vendor (e.g. ORATS, Polygon) — never a brokerage.

## 2. Free history

| Source | Content | Since | Use | Point in time |
|---|---|---|---|---|
| SqueezeMetrics DIX/GEX | dark-pool index, dealer gamma (market level) | 2011 | macro lab inputs | next session |
| CFTC TFF (financial futures) | positioning of dealers, asset managers, leveraged funds in S&P, Nasdaq, rates, dollar futures | 2006 | macro lab inputs | Tuesday data, released Friday 3:30 PM ET → used from the next Monday |
| FINRA ATS weekly | dark-pool share volume per stock per week | 2014 (Tier 1) | flow lab: ATS share of volume, its change | published 2 weeks (Tier 1) after the week → from `lastUpdateDate`+1 session |
| SEC 13F | institutional holdings per stock per quarter | 2013 | lab: change in number of holders / shares held (buckets 5-7) | from filing date + 1 session |

Each enters its lab with the existing pre-registered tests (train/test split, t >= 3,
positive in most periods, up and down markets). Passing inputs feed the macro regime /
lab leads; failing ones are reported and not used.

## 3. Pre-registered macro inputs (written before the first run, 2026-12-19)

Added to the macro lab's input list with the lab's unchanged rules (756-session z-score,
train 2000-2015 / test 2016+, horizons 5/21/63 on SPY, QQQ, IWM, composite entry at train
t >= 2): `dix` (+1, 5-session mean), `gex` (-1), `cot_levfund` (-1, leveraged-fund net
E-mini position / OI), `cot_assetmgr_change` (+1, 13-week change of asset-manager net / OI).
DIX/GEX start 2011, so their train window is short (z-scores from ~2012); that is reported,
not worked around.

## 4. Pre-registered off-exchange metrics (written before the first run, 2026-12-19)

FINRA's API keeps only ~5 years (weeks from 2021-12), so: train = dates <= 2023-12-31,
test = 2024-01-01 onward; horizons 5/21/63; universes all stocks and $2B+; the flow lab's
quintile spread and the signal lab's pass bar (same as scripts/run_flow_eval.py).
Weekly share = that kind's FINRA shares / the stock's total volume that week; metric = the
share minus its own previous-12-week mean (>= 8 weeks), used from the session after FINRA
first published the week.
- `ats_share_change` (+1): a jump in dark-pool share — institutions working orders quietly.
- `retail_share_change` (-1): a jump in wholesaler (mostly retail) share — attention
  buying that later reverses.

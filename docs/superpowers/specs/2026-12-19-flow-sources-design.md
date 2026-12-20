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

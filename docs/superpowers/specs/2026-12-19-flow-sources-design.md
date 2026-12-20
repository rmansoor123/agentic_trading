# Free flow & options sources — design (2026-12-19)

**Status:** user decision 2026-12-19: "start with free sources first"; user has a Schwab
account and wants Schwab used for data only — "not mess with my account in any way".

## 1. Schwab — read-only market data

- **Scope.** Market Data API only: quotes (bid/ask/last/volume), option chains (greeks,
  IV, open interest, volume), price history, movers. No account, position, order,
  preference or streaming endpoints — the streamer's credentials come from the
  Accounts-and-Trading product, which this project never subscribes to.
- **Three locks.** (1) The developer app is registered with only the "Market Data
  Production" product, so Schwab itself refuses anything else. (2) The client allows
  only HTTP GET to paths under `/marketdata/v1/`; any other method or path raises before
  a request is made (tested). (3) App key/secret in `.env`; the OAuth token file in
  `data/schwab/token.json`, mode 600, git-ignored. Nothing in the repo can place,
  change or read orders or balances.
- **Login.** OAuth authorization-code flow, run once by the user
  (`scripts/schwab_auth.py login`: open URL, log in at Schwab, paste the redirect URL).
  Access token refreshes automatically (30 min); Schwab's refresh token lasts 7 days, so
  the user re-logs in weekly — the script warns 24 h ahead.
- **Use.** (a) Nightly option-chain snapshot after the close for the live watchlist + S&P
  500: per underlying, per expiry within 60 days, call/put volume, open interest, IV,
  delta — to `data/options/chains/<date>.parquet`. Schwab keeps no history, so this
  builds ours from day one; option signals (put/call volume, IV spread, skew) can be lab
  tested once enough accrues. (b) Live: put/call and IV on the Live page from
  snapshots (budget: Schwab's 120 requests/minute).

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

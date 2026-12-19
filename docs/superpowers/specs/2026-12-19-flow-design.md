# Flow: where buying and selling pressure shows up — design

Date: 2026-12-19. Status: approved by the user ("ok lets keep building") after the question
"how do you know buyers stepped in — can we tell where marginal buying/selling is?".

Every trade has a buyer and a seller, so the measurable thing is **pressure**: which side
paid up, and on how much volume. This sub-project adds the free data and the metrics, and
tests them before anything is wired into the signal lab (a follow-up, after the parallel
`market-view` branch that edits `src/barstore/lab/` merges).

## Data (free, no EODHD calls)

| Table | Source | History | Point in time |
|---|---|---|---|
| `data/flow/short_volume/<date>.parquet` | FINRA Reg SHO consolidated NMS daily files `CNMSshvol<YYYYMMDD>.txt` | 2018-08-01 → | published ~6 PM ET the same day → used from the **next session** |
| `data/flow/short_interest.parquet` | FINRA `consolidatedShortInterest` (api.finra.org, public) | settlement 2017-12-29 → | no publication date in the data; FINRA disseminates ~7 business days after settlement → used from **8 sessions after settlement** (`available_from`) |

FINRA's `TotalVolume` is the volume its facilities saw (off-exchange), not the consolidated
tape: `short_ratio` = short / FINRA volume (share of off-exchange volume sold short) and
`short_of_consolidated` = short / our consolidated daily volume are both kept.

ETF flows from shares outstanding: **skipped**. EODHD exposes one current shares figure
per fund, not a daily history, so creations/redemptions cannot be measured historically
or tested; snapshotting it daily would start a history but nothing could be evaluated for
months. Revisit with a vendor that publishes daily shares outstanding.

Nightly: `scripts/ingest_finra.py update` and `scripts/precompute_flow.py` run in the 6 AM
job (FINRA publishes after the evening run), as warnings-only steps.

## Metrics (pre-registered, `barstore.flow.pressure`)

Per ticker, from adjusted OHLC and raw volume; every value uses only its own day and
earlier. Direction = the side expected to outperform, fixed here before any run.

| Metric | Definition | Direction |
|---|---|---|
| `acc_dist_20`, `acc_dist_60` | accumulation days − distribution days (up / down close on volume above the prior-50-session average) | + |
| `updown_vol_20`, `updown_vol_60` | log(up-day volume / down-day volume) | + |
| `clv_20`, `clv_60` | mean close location ((C−L)−(H−C))/(H−L) | + |
| `cmf_20` | Chaikin money flow Σ(CLV·V)/ΣV | + |
| `obv_slope_20` | Σ sign(return)·V / ΣV (OBV change over 20 sessions, volume-normalised) | + |
| `short_ratio_5` | 5-session mean of short / FINRA volume (lagged 1 session) | − |
| `short_ratio_z` | (5-session mean − 20-session mean) / 20-session std of the daily ratio | − |
| `short_of_consolidated_5` | 5-session mean of short volume / consolidated volume | − |
| `si_pct_shares` | short interest / shares outstanding | − |
| `days_to_cover` | short interest / 20-session average consolidated volume | − |
| `si_change` | short interest / previous settlement's − 1 | − |

## Evaluation (`scripts/run_flow_eval.py`, `barstore.flow.evaluate`)

- Universes: the lab's — price ≥ $5 and 20-day dollar volume ≥ $1M on raw prices ("all"),
  plus point-in-time market cap ≥ $2B ("large").
- Horizons: 5, 21, 63 sessions; enter next open, exit close h sessions later; returns
  winsorised 1/99% per date.
- Series per date: top-quintile minus bottom-quintile mean return in the registered
  direction (≥ 50 ranked names a date). Also reported: rank IC, long leg (top − mean),
  short leg (mean − bottom), non-overlapping t (every h-th date).
- Periods: price metrics train 2010–2017, **test 2018 →**; FINRA metrics train to 2021,
  **test 2022 →**. Nothing is chosen on train (the direction is registered); train is
  shown only as a same-sign check.
- Pass: the signal lab's bar on the test series (`barstore.lab.verdict.judge`: Newey-West
  t ≥ 3 shrunk for small samples, ≥ 4 of 5 sub-periods positive, positive in SPY-up and
  SPY-down markets) AND a positive train mean.
- Sanity table: LSCC 2026-11-11 → 2026-12-18 (the user's "evergreen" example).

## Intraday net buying (`barstore.flow.netbuy`)

- Live: tick rule on the EODHD trade stream (one venue): uptick = buyer-initiated,
  downtick = seller, zero tick keeps the last sign. Per ticker: buy, sell, net, net/total
  and the cumulative net line by minute — `/api/intraday/netbuy`, the Live page's
  "Net buy" column with a sparkline. Rebuilt from the day's spill on restart; temporary
  like every live tick (purged after 8 PM ET).
- History: bulk volume classification on 1-minute bars (buy fraction Φ(ΔP/σ), σ = the
  previous session's std of 1-minute changes).
- Intraday lab strategy 8, `net_buying` (grid fixed: window 30/60 min × follow/divergence
  × threshold 0.1/0.2 = 8 combos): enter at the bar after the window, exit at the close.
  The intraday lab's rules: combo chosen on 2022–2024, verdict on 2025 →.

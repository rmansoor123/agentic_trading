"""Prose for the glossary page — what each metric means and how each setup works.

Kept beside the code rather than in a document so it is updated in the same commit as
the logic it describes. Structure (buckets, metrics per bucket, model factors) is read
from barstore.horizons at request time; only the explanations live here.

`calibration` fields record what was MEASURED, including where the measurement was
unflattering. A glossary that only lists what a gate is supposed to do, and never what
it was found to do, is marketing.
"""

PIPELINE_DOCS = [
    {"step": "Universe gate",
     "what": "Common stock only, market cap >= $300M, dollar volume >= $5M/day, price >= $5.",
     "why": "Excludes ETFs outright, which is what keeps leveraged and inverse products "
            "out of a single-name watchlist however much volume they trade. Roughly "
            "1,905 names survive from ~12,400 securities."},
    {"step": "Trading-session filter",
     "what": "Dates are kept only if a meaningful fraction of the universe printed a "
             "bar (25% of a centred 21-day rolling median).",
     "why": "The vendor prints on days the market was closed — 47 rows on Labor Day "
            "2026-09-07, including sub-penny prints and a $8,252 close on a $5 stock. "
            "That was enough to move max(date) onto a shut market, and max(date) is "
            "where every as_of came from, so leads carried a date that never traded. "
            "Coverage rather than a holiday calendar: it needs no extra feed, survives "
            "half-days, and catches feed outages too. Finds 349 non-sessions across "
            "1962-2026 and every one is a real market holiday."},
    {"step": "Metric computation",
     "what": "51 metrics per ticker, nightly, derived from the horizon registry.",
     "why": "Adding a metric to a Horizon is enough to get it computed — there is no "
            "second list to keep in sync."},
    {"step": "Detection (buckets 0-4) or Ranking (buckets 5-7)",
     "what": "Short horizons match a named pattern; long horizons rank the universe "
             "cross-sectionally.",
     "why": "A 3-day trade is pattern recognition; a 6-month thesis is a claim that a "
            "name ranks well on characteristics that persist. Applying one method at the "
            "other's horizon is what produced outlier-driven leads previously."},
    {"step": "Trade construction",
     "what": "Entry, stop and target. Setups take them from structure; composite buckets "
             "take them from the horizon's own ATR bands.",
     "why": "A lead without a stop is an alert, not a trade."},
    {"step": "Horizon feasibility cap",
     "what": "Reward is capped at what the holding period can plausibly travel — "
             "expected movement scales with ATR x sqrt(n).",
     "why": "An uncapped measured move once priced a 25% objective on a 3-10 day trade. "
            "That buys a flattering R:R with an unreachable target, which is worse than "
            "a poor R:R because it hides."},
    {"step": "Risk gates",
     "what": "Minimum R:R, a stop-width band in ATR, and a minimum ATR.",
     "why": "The ATR floor exists because range contraction taken to its extreme selects "
            "flatlined price action rather than coiled springs — one name passed every "
            "base gate with a 0.14% ATR and a target 0.36% away."},
    {"step": "Sizing",
     "what": "Shares from account equity and risk-per-trade, capped by max position size.",
     "why": "Unset by default: an invented account size is worse than none, so leads "
            "arrive unsized until you configure one."},
    {"step": "Portfolio caps and ranking",
     "what": "One lead per ticker, a per-sector cap, then top N by strength.",
     "why": "Setups cluster. A market-wide pullback drops a whole sector into one bucket "
            "on one day, and ten correlated positions is one position at ten times the "
            "size."},
]

METRIC_DOCS = {
    "atr_pct": {"label": "ATR %", "group": "volatility",
                "what": "Average true range over 14 days, as a fraction of price.",
                "why": "The unit every threshold is expressed in. A 0.2% move means "
                       "something different on a quiet mega-cap than on a biotech; ATR "
                       "makes thresholds portable across names. MEASURED 2026-08-30: it "
                       "is also the STRONGEST factor in the library — IC -0.023, stable "
                       "across 1/5/21/63 days (the low-volatility anomaly). It was used "
                       "only for sizing until then; now it is alpha in buckets 5-7."},
    "adr_pct": {"label": "Average daily range %", "group": "volatility",
                "what": "Mean (high-low)/close over 20 days.",
                "why": "Sets realistic targets — a 5% objective on a 1.5% ADR name is "
                       "fantasy."},
    "ret_1d": {"label": "1-day return", "group": "short-horizon return",
               "what": "Close vs the prior close.", "why": "Bucket 2 input."},
    "ret_2d": {"label": "2-day return", "group": "short-horizon return",
               "what": "Close vs 2 bars ago.",
               "why": "Bucket 2 input — the middle of the 1/2/3-day reversal window."},
    "ret_3d": {"label": "3-day return", "group": "short-horizon return",
               "what": "Close vs 3 bars ago.",
               "why": "The dip that an overnight bounce is buying. Measured: deeper is "
                      "monotonically better out to -12%."},
    "ret_5d": {"label": "5-day return", "group": "short-horizon return",
               "what": "Close vs 5 bars ago.", "why": "Bucket 3 input."},
    "ret_10d": {"label": "10-day return", "group": "short-horizon return",
                "what": "Close vs 10 bars ago.", "why": "Bucket 3 input."},
    "clv": {"label": "Close location value", "group": "bar structure",
            "what": "Where the bar closed within its own range, from -1 (on the low) to "
                    "+1 (on the high).",
            "why": "The single most useful one-bar tell for overnight trades. MEASURED: "
                   "essentially flat across its whole range — it adds no detectable edge "
                   "on 5 years of data."},
    "day_streak": {"label": "Day streak", "group": "bar structure",
                   "what": "Consecutive up days (+n) or down days (-n).",
                   "why": "Context for exhaustion."},
    "pullback_20d": {"label": "Pullback from 20-day high", "group": "position",
                     "what": "Current close relative to the highest close in 20 days.",
                     "why": "Distinguishes a shallow pause from a broken trend. The "
                            "pullback-in-uptrend setup lives here."},
    "range_contraction": {"label": "Range contraction", "group": "compression",
                          "what": "Recent 5-day average range divided by the 20-day "
                                  "average, normalised by price.",
                          "why": "Below 1 means coiling. MEASURED: strongly predictive — "
                                 "0.70 nearly doubles baseline expectancy while 0.95 is "
                                 "worse than doing nothing. Price-normalised, or a name "
                                 "that merely rose would read as expanding."},
    "volume_dryup": {"label": "Volume dry-up", "group": "compression",
                     "what": "Recent 5-day average volume over the 20-day average.",
                     "why": "Volume drying into a pullback is constructive; expanding "
                            "into one is not. MEASURED: monotonic — tighter is better."},
    "rsi": {"label": "RSI (14)", "group": "oscillator",
            "what": "Relative strength index.",
            "why": "Mean-reversion signal at bucket 2, trend-strength filter at bucket 4 "
                   "— the same number means opposite things by horizon. MEASURED: adds "
                   "real edge in bucket 2 (tighter is better) and none at all in bucket 3."},
    "stochastic": {"label": "Stochastic %K", "group": "oscillator",
                   "what": "Position within the recent high-low range.",
                   "why": "Short-horizon reversal input."},
    "bollinger_pctb": {"label": "Bollinger %B", "group": "oscillator",
                       "what": "Where price sits inside its Bollinger bands.",
                       "why": "Short-horizon stretch."},
    "obv_slope": {"label": "OBV slope", "group": "volume",
                  "what": "Slope of on-balance volume over 20 days.",
                  "why": "Whether volume confirms the price move."},
    "macd": {"label": "MACD histogram", "group": "trend",
             "what": "MACD line minus its signal line.",
             "why": "Trend acceleration. Stored as the histogram — storing the whole "
                    "dict once made every setup reading it silently reject."},
    "adx": {"label": "ADX (14)", "group": "trend",
            "what": "Average directional index.",
            "why": "Whether a name is trending or chopping. Momentum setups require it."},
    "ma_cross": {"label": "50/200 spread", "group": "trend",
                 "what": "50-day MA over 200-day MA, as a percentage.",
                 "why": "Long-term trend state."},
    "ma50": {"label": "50-day MA", "group": "trend", "what": "Simple 50-day average.",
             "why": "Structural support and a stop reference."},
    "ma200": {"label": "200-day MA", "group": "trend", "what": "Simple 200-day average.",
              "why": "The line that separates a dip from a downtrend."},
    "trend_template": {"label": "Trend template", "group": "trend",
                       "what": "Price above the 50, 150 and 200-day MAs with the 200 rising.",
                       "why": "A single pass/fail trend qualifier."},
    "pct_52w": {"label": "52-week range position", "group": "position",
                "what": "Where price sits between its 52-week low and high.",
                "why": "MEASURED 2026-08-30: it IS predictive (+0.0119 IC at 1 day) but "
                       "decays to +0.0030 by 63 days — a SHORT-horizon factor. The "
                       "walk-forward separately showed every fold preferring 0.50-0.70 "
                       "over the 0.85 base_breakout used at 10-30 days, so that gate was "
                       "loosened to 0.70. Correlates 0.77 with ma_cross, so weighting "
                       "both counted one signal twice; ma_cross was cut from bucket 5."},
    "swing_low_10": {"label": "10-day swing low", "group": "structure",
                     "what": "Lowest low of the last 10 bars.",
                     "why": "Where a structural stop belongs."},
    "high_20": {"label": "20-day high", "group": "structure",
                "what": "Highest close of the last 20 bars.",
                "why": "The level a pullback is measured from and a target projected from."},
    "pdh": {"label": "Prior day high", "group": "structure",
            "what": "Previous session's high.", "why": "Intraday reaction level."},
    "pdl": {"label": "Prior day low", "group": "structure",
            "what": "Previous session's low.", "why": "Intraday reaction level and stop."},
    "pdc": {"label": "Prior day close", "group": "structure",
            "what": "Previous session's close.", "why": "Gap reference."},
    "gap_pct": {"label": "Gap %", "group": "gaps",
                "what": "Today's open versus the prior close.", "why": "Overnight move."},
    "gap_rate": {"label": "Gap frequency", "group": "gaps",
                 "what": "Share of the last 252 days that gapped more than 1%.",
                 "why": "Per-name overnight risk. Some names gap 45% of days and others "
                        "14% — the same overnight hold is a different trade on each."},
    "gap_continuation": {"label": "Gap continuation rate", "group": "gaps",
                         "what": "Share of gap days that closed beyond their open in the "
                                 "gap's direction.",
                         "why": "Gap-and-go versus gap-and-fade, measured rather than "
                                "assumed. Observed values cluster near 50% — close to a "
                                "coin flip, which argues against naive gap strategies."},
    "rs_spy": {"label": "Relative strength vs SPY", "group": "relative",
               "what": "63-day return minus SPY's.",
               "why": "A name rising with the market is beta, not momentum. Was silently "
                      "null across all 5,936 tickers until the benchmark table was repaired."},
    "rs_sector": {"label": "Relative strength vs sector", "group": "relative",
                  "what": "63-day return minus the sector-peer average.",
                  "why": "Separates a leader from a name carried by its sector."},
    "mom_21": {"label": "1-month momentum", "group": "momentum",
               "what": "21-day return.", "why": "Bucket 4 input."},
    "mom_63": {"label": "3-month momentum", "group": "momentum",
               "what": "63-day return.", "why": "Bucket 5 input."},
    "mom_126": {"label": "6-month momentum", "group": "momentum",
                "what": "126-day return.", "why": "Buckets 5-7 input."},
    "mom_12_1": {"label": "12-1 momentum", "group": "momentum",
                 "what": "12-month return excluding the most recent month.",
                 "why": "The classic momentum factor. The skipped month avoids the "
                        "short-term reversal that drives bucket 2."},
    "pe": {"label": "P/E", "group": "value", "what": "Price to earnings.",
           "why": "Zero is treated as MISSING, not cheap — 552 of 1,905 names arrive with "
                  "pe = 0 and none negative, i.e. loss-makers stored as zero. Left as-is "
                  "every loss-making company would rank as infinitely cheap."},
    "pb": {"label": "P/B", "group": "value", "what": "Price to book.",
           "why": "Sector-neutralised — without it 'cheap' mostly means 'is a bank'."},
    "ps": {"label": "P/S", "group": "value", "what": "Price to sales.", "why": "Value input."},
    "peg": {"label": "PEG", "group": "value", "what": "P/E over growth.",
            "why": "Value adjusted for growth."},
    "ev_ebitda": {"label": "EV/EBITDA", "group": "value",
                  "what": "Enterprise value to EBITDA.",
                  "why": "Capital-structure-neutral valuation."},
    "roe": {"label": "Return on equity", "group": "quality", "what": "Net income over equity.",
            "why": "Quality. Zero and negative are REAL values here, unlike the ratios."},
    "profit_margin": {"label": "Profit margin", "group": "quality",
                      "what": "Net income over revenue.", "why": "Quality."},
    "eps_growth": {"label": "EPS growth", "group": "quality",
                   "what": "Next-year estimate versus current EPS.", "why": "Growth."},
    "dividend_yield": {"label": "Dividend yield", "group": "income",
                       "what": "Annual dividend over price.",
                       "why": "Zero is a real value — most companies pay none."},
    "analyst": {"label": "Analyst upside", "group": "analyst",
                "what": "Consensus target over current price.",
                "why": "Only the level is stored; revision DIRECTION is the stronger "
                       "signal and is not yet available."},
    "close": {"label": "Close", "group": "context", "what": "Latest close.", "why": "Entry reference."},
    "dollar_volume": {"label": "Dollar volume", "group": "context",
                      "what": "20-day average of close x volume.",
                      "why": "Liquidity gate — and, MEASURED 2026-09-08, the strongest "
                             "single factor in the system: log(dollar_volume) scores "
                             "ICIR -0.49 at 63 days against a reference standard of "
                             "0.5, better than anything else measured here. It had "
                             "never been evaluated because the IC harness only scored "
                             "price-derived columns. Negative sign: thinner names "
                             "returned more. The effect concentrates in the thinner "
                             "half of the universe and INVERTS inside the most-liquid "
                             "half, which bounds where it is usable. Not yet on any "
                             "horizon."},
    "market_cap": {"label": "Market cap", "group": "context", "what": "Shares x price.",
                   "why": "Universe gate."},
    "sector": {"label": "Sector", "group": "context", "what": "GICS-style sector.",
               "why": "Sector-neutral ranking and the per-sector position cap."},
}

SETUP_DOCS = {
    2: [
        {"name": "oversold_bounce", "thesis": "Short-term reversal",
         "what": "A structurally intact uptrend that sold off hard over three days, is "
                 "oversold, and closed weak.",
         "gates": ["3-day return <= -5%", "RSI <= 30", "closed in the lower fifth of its range",
                   "above the 200-day MA with 50 > 200"],
         "construction": "Stop below the 10-day swing low, capped at 1 ATR. Target 2 ATR — "
                         "expected travel over 2-3 bars is about 1.4 ATR, so the objective "
                         "stays reachable.",
         "calibration": "Baseline expectancy +0.040R. Decline depth is monotonic: -0.12 "
                        "scores +0.083R, double baseline. RSI is monotonic too: <=25 gives "
                        "+0.067R against +0.057R at <=50. Close location is flat across its "
                        "whole range and adds nothing measurable.",
         "refine": ["Require a deeper decline (-8% or -12%) for fewer, better leads",
                    "Drop the close-location gate — it does not earn its place",
                    "Add sector or market regime conditioning: a bounce in a falling "
                    "market is a different trade",
                    "Wait for a confirming up-day rather than buying the falling knife"]},
        {"name": "strong_close_continuation", "thesis": "Overnight continuation",
         "what": "An up day that closed on its high, in an uptrend, with volume confirming "
                 "and no sign of exhaustion.",
         "gates": ["closed in the top 15% of its range", "up on the day",
                   "price > 50-day > 200-day MA", "RSI <= 72", "OBV slope positive"],
         "construction": "Stop below the prior day's low, capped at 1 ATR. Target 2 ATR.",
         "calibration": "Not yet swept independently — the close-location result from the "
                        "bounce setup suggests the CLV gate may be weaker than it looks.",
         "refine": ["Sweep the CLV and RSI gates against fwd_1d and fwd_3d",
                    "Add relative volume, once the intraday volume curve exists",
                    "Condition on gap statistics: a name that gaps 45% of days carries "
                    "very different overnight risk from one that gaps 14%"]},
    ],
    3: [
        {"name": "pullback_in_uptrend", "thesis": "Trend continuation",
         "what": "A confirmed uptrend that has pulled back modestly on drying volume and "
                 "a contracting range — buying weakness inside strength.",
         "gates": ["price > 200-day MA, 50 > 200", "3-12% off the 20-day high",
                   "volume dry-up <= 0.65", "range contraction <= 0.70", "RSI 30-65"],
         "construction": "Stop below the 10-day swing low plus an ATR buffer. Target is a "
                         "measured move (prior high plus the pullback's own height), capped "
                         "at 4 ATR.",
         "calibration": "Baseline expectancy +0.038R at fwd_5d. Volume dry-up is monotonic "
                        "(0.60 gives +0.071R, nearly double baseline; 0.90 gave only "
                        "+0.044R). Range contraction is the strongest single gate — 0.70 "
                        "scores +0.058R while the previous 0.95 scored +0.030R, WORSE than "
                        "baseline. RSI is flat across its entire range and contributes "
                        "nothing. The trend filter alone scores +0.030R, also below "
                        "baseline: it is setup logic, not edge.",
         "refine": ["Tighten range contraction further — 0.50 scored +0.132R, though on "
                    "only 825 observations across 453 dates",
                    "Drop the RSI band entirely and measure whether anything changes",
                    "Add a relative-strength gate so the setup buys leaders, not laggards",
                    "Condition on market regime — pullbacks behave differently in "
                    "uptrends and drawdowns"]},
    ],
    4: [
        {"name": "momentum_continuation", "thesis": "Momentum",
         "what": "A confirmed outperformer, trending, that has not gone parabolic.",
         "gates": ["trend template pass", "rs_spy > 0 (outperforming, not merely rising)",
                   "MACD > 0", "ADX >= 20", "within 10% of the 20-day high",
                   "21-day momentum <= 40%"],
         "construction": "Stop below the tighter of the 50-day MA and the swing low, capped "
                         "at 3 ATR. Measured-move target capped at 4.5 ATR.",
         "calibration": "NEGATIVE RESULT. Baseline expectancy at fwd_21d is +0.163R and "
                        "every momentum gate scored BELOW it: pct_52w >= 0.90 gives "
                        "+0.127R, >= 0.50 gives +0.147R. Over 2021-2026 being near "
                        "52-week highs underperformed the gated universe. That window "
                        "contains a large drawdown and recovery, so this may be regime- "
                        "specific — but on the evidence available these gates do not add "
                        "edge. Thresholds were deliberately NOT loosened to chase the "
                        "sample. Treat bucket 4 leads as unproven.",
         "refine": ["Test over a longer window and separately by regime",
                    "Try 12-1 momentum instead of 21-day, which is closer to the "
                    "published effect",
                    "Add earnings-drift conditioning once a calendar is ingested",
                    "Consider that this horizon may simply not reward momentum in the "
                    "current market"]},
        {"name": "base_breakout", "thesis": "Breakout",
         "what": "A tight base near 52-week highs with volume and structure confirming.",
         "gates": ["52-week range position >= 0.85", "range contraction <= 0.85",
                   "within 5% of the 20-day high", "price > 50 > 200-day MA",
                   "OBV and relative strength non-negative"],
         "construction": "Stop below the base low. Target projects the base height from "
                         "its top, capped at 4.5 ATR.",
         "calibration": "Not yet swept. The pct_52w result above applies and is "
                        "unflattering.",
         "refine": ["Sweep the contraction and 52-week gates directly against fwd_21d",
                    "Require a volume expansion on the breakout bar itself",
                    "Measure base DURATION, not just tightness — a three-week base and a "
                    "three-month base are different setups"]},
    ],
}

REGIME_DOC = {
    "what": "Factor orientation depends on the market regime, not on a fixed sign.",
    "why": "Measured 2026-08-30: every factor's IC spread ACROSS regimes exceeds its "
           "average IC, most by several times. atr_pct runs +0.031 in falling volatile "
           "markets and -0.025 in rising volatile ones; pct_52w runs +0.019 in calm "
           "uptrends and -0.030 in down/high. Averaging those to one number is what made "
           "the factor library look like noise — the signals are CONDITIONAL, not weak.",
    "rules": [
        "Regime is trend (price vs the 200-day MA) crossed with volatility (realised vol "
        "vs its expanding median). Both use only data available at that date.",
        "A factor only flips where the measured IC difference is at least 0.02 — the size "
        "of an entire ordinary equity factor. Smaller differences are noise.",
        "Unmeasured or unknown regimes fall back to the base orientation, so behaviour is "
        "unchanged where there is no evidence. down/low occurred on 4 trading days in "
        "five years and is deliberately not modelled.",
        "Orientation is +1 or -1 only. A 0 would silently drop the factor and change the "
        "composite's denominator; suppression is a separate decision.",
    ],
    "table": [
        {"factor": "atr_pct", "down/high": "+1", "up/high": "-1", "up/low": "+1",
         "evidence": "IC +0.0307 / -0.0246 / +0.0123 (spread 0.055)"},
        {"factor": "pct_52w", "down/high": "-1", "up/high": "-1", "up/low": "+1",
         "evidence": "IC -0.0303 / -0.0048 / +0.0192 (spread 0.050)"},
        {"factor": "pullback_20d", "down/high": "-1", "up/high": "+1", "up/low": "-1",
         "evidence": "IC -0.0335 / +0.0126 / -0.0039 (spread 0.046)"},
        {"factor": "ma_cross", "down/high": "-1", "up/high": "-1", "up/low": "+1",
         "evidence": "IC -0.0153 / -0.0083 / +0.0166 (spread 0.032)"},
    ],
}

COMPOSITE_DOC = {
    "what": "Buckets 5-7 rank the whole gated universe rather than matching a pattern.",
    "how": [
        "Every factor is RANK-normalised to [-1, 1], not z-scored. Raw z reached |75| on "
        "this universe and a single data artifact could carry an entire category; a rank "
        "is indifferent to how extreme the extreme is.",
        "Value and quality factors are ranked WITHIN SECTOR, with a global fallback for "
        "sectors below ten names — otherwise 'cheap' largely means 'is a bank', and a "
        "two-name sector would manufacture a +1 and a -1 out of nothing.",
        "Category scores are averaged, then weighted across categories, dividing by the "
        "weight of categories that HAVE DATA so a name is not penalised for data it "
        "never had.",
        "Confidence is coverage x sqrt(agreement x breadth). Coverage multiplies outside "
        "the root; folding it in let a cube root compress it upward, so a name with 1 of "
        "11 factors present scored 45. Below 50% coverage a name is not ranked at all — "
        "missing data is a gate, not a discount.",
        "There is no 'strength' term based on the score's own percentile. The previous "
        "design had one, which guaranteed the most extreme name looked confident whether "
        "or not anything agreed with it.",
    ],
    "refine": [
        "Fit category weights by information coefficient instead of using the current "
        "reasoned priors, shrunk heavily toward equal weight",
        "Add earnings-drift and analyst revision factors once that data is ingested",
        "Measure IC and quantile monotonicity per factor before trusting any weight",
        "Neutralise by size and beta as well as sector",
    ],
}


# Where each kind of information lives. Served so the map itself is in the URL rather
# than something you have to be told.
REFERENCE_LAYERS = [
    {"what": "Why a threshold is the value it is",
     "where": "Decisions tab (this page) / docs/DECISIONS.md",
     "detail": "Every model change with the evidence behind it, append-only. Read this "
               "first when a number looks arbitrary — if an entry has no evidence line, "
               "it is a guess and says so."},
    {"what": "What each metric means and why it is computed",
     "where": "Metrics tab / webapp/backend/glossary_docs.py",
     "detail": "All 51 metrics with what they are, why they are there, and what "
               "measurement found — including the ones measured to add nothing."},
    {"what": "What each setup looks for and how its trade is built",
     "where": "Horizons tab / src/barstore/setups/",
     "detail": "Gates, entry/stop/target construction, calibration result, and concrete "
               "ways to refine it."},
    {"what": "How a lead is produced, end to end",
     "where": "Pipeline tab / src/barstore/leads.py",
     "detail": "The eight steps from universe gate to published lead, each with the "
               "reason it exists."},
    {"what": "The horizon buckets themselves",
     "where": "Horizons tab / src/barstore/horizons.py",
     "detail": "Single source of truth: holding window in trading days, method, engine, "
               "stop band, and the metrics each bucket requires."},
    {"what": "The actual threshold values in force",
     "where": "config.yaml",
     "detail": "Every gate value, namespaced per setup, with the calibration finding in "
               "a comment beside it."},
    {"what": "What exists and what is planned",
     "where": "ROADMAP.md",
     "detail": "State snapshot and ordered next steps."},
    {"what": "Research on one symbol",
     "where": "Research page / GET /api/research/{ticker}",
     "detail": "On demand only — nothing is precomputed and asking about a ticker does "
               "not make it a lead. Shows every setup gate with this name's actual "
               "value, its rank in each composite model, trade levels when it qualifies, "
               "and how those setups have performed in the ledger."},
    {"what": "Today's leads",
     "where": "Horizons page",
     "detail": "Entry, stop, target, R:R and rationale per lead, by bucket."},
]

REPRODUCE_COMMANDS = [
    {"label": "In-sample threshold sweeps",
     "cmd": "BARSTORE_DATA_DIR=./data .venv/bin/python scripts/calibrate_setups.py 5"},
    {"label": "Purged walk-forward validation",
     "cmd": "BARSTORE_DATA_DIR=./data .venv/bin/python scripts/validate_setups.py 5"},
    {"label": "Factor IC / decay / redundancy",
     "cmd": "BARSTORE_DATA_DIR=./data .venv/bin/python scripts/evaluate_factors.py 5"},
    {"label": "Rebuild metrics then leads",
     "cmd": "BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_metrics.py && "
            "BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_leads.py"},
]


# What each config parameter controls. The VALUE is never written here — it is read
# from config.yaml at request time — so the page cannot drift from what actually runs.
# An earlier version wrote thresholds into the gate prose by hand, which meant editing
# config.yaml silently made the documentation wrong.
PARAM_DOCS = {
    # gates
    "ret_3d_max":        ("3-day return ceiling", "The dip must be at least this deep. "
                          "Measured monotonic: deeper is better out to -12%."),
    "ret_1d_min":        ("1-day return floor", "Must be an up day."),
    "rsi_max":           ("RSI ceiling", "Means opposite things by setup — an oversold "
                          "requirement in a bounce, an exhaustion guard in a continuation. "
                          "Namespaced per setup for exactly that reason."),
    "rsi_min":           ("RSI floor", "Momentum cooled but not broken."),
    "clv_max":           ("Close-location ceiling", "Closed weak — capitulation rather "
                          "than an orderly drift. MEASURED: flat across its range, no edge."),
    "clv_min":           ("Close-location floor", "Closed on the high."),
    "pullback_min":      ("Minimum pullback", "A pullback must actually exist."),
    "pullback_max":      ("Maximum pullback", "Deeper than this is a broken trend, not a dip."),
    "dryup_max":         ("Volume dry-up ceiling", "Volume must be drying into the "
                          "pullback. OOS-VALIDATED: all 5 folds chose 0.60."),
    "contraction_max":   ("Range-contraction ceiling", "The range must be tightening. "
                          "MEASURED unstable — folds split between 1.10 and 0.50."),
    "pct_52w_min":       ("52-week range floor", "Near the highs. MEASURED: predictive at "
                          "1-5 days but decays by 63d; folds preferred 0.50-0.70 over 0.85."),
    "adx_min":           ("ADX floor", "Trending rather than chopping."),
    "macd_min":          ("MACD floor", "Trend accelerating."),
    "rs_spy_min":        ("Relative-strength floor", "Must OUTPERFORM the market — a name "
                          "rising with it is beta, not momentum."),
    "trend_template_min": ("Trend template", "Price above the 50/150/200-day MAs with the "
                           "200 rising. Pass/fail."),
    "mom_21_max":        ("21-day momentum ceiling", "Not already parabolic."),
    "obv_min":           ("OBV slope floor", "Volume confirms the move."),
    "min_atr_pct":       ("Minimum volatility", "Rejects names too quiet to deliver a "
                          "tradeable move — one passed every base gate with a 0.14% ATR."),
    # construction
    "stop_atr_buffer":   ("Stop buffer", "ATR multiples below the structural level, so a "
                          "stop is not sitting exactly on support."),
    "max_stop_atr":      ("Stop-width cap", "A short-horizon trade cannot pay for a "
                          "swing-sized stop; the tighter of structure and this is used."),
    "target_atr":        ("Target distance", "In ATR, scaled to what the horizon can travel."),
    "measured_move_mult": ("Measured-move multiple", "Target projects the prior high plus "
                           "this multiple of the setup's own height."),
    "max_reward_atr":    ("Reward ceiling", "Expected travel scales with ATR x sqrt(n). "
                          "Without this an uncapped move priced a 25% objective on a "
                          "3-10 day trade — a flattering R:R with an unreachable target."),
    "swing_low_window":  ("Swing-low lookback", "Bars used to find the structural stop."),
    "high_window":       ("High lookback", "Bars used to measure the pullback and target."),
    # risk gates
    "min_risk_atr":      ("Minimum stop width", "A stop this close to entry is noise, not risk."),
    "max_risk_atr":      ("Maximum stop width", "Wider than this and the horizon cannot pay for it."),
    "min_rr":            ("Minimum reward-to-risk", "Applied AFTER the reward cap, so a "
                          "trade cannot buy its R:R with an unreachable target."),
    # composite
    "min_coverage":      ("Minimum factor coverage", "Below this a name is not ranked at "
                          "all. Half the factors missing is missing DATA, not a weak "
                          "signal — a gate, not a discount."),
    "min_sector_size":   ("Minimum sector size", "Smaller sectors fall back to a global "
                          "rank; two names in a sector would manufacture a +1 and a -1."),
    "min_confidence":    ("Minimum confidence", "coverage x sqrt(agreement x breadth)."),
    "stop_atr":          ("Stop distance", "From the bucket's own ATR band — no chart "
                          "pattern supplies one for a composite lead."),
    "reward_atr":        ("Target distance", "Widens with the holding period."),
    # portfolio
    "account_equity":    ("Account equity", "Unset by default. Leads carry entry/stop/"
                          "target and R:R but no share count — an invented account size "
                          "is worse than none."),
    "risk_per_trade_pct": ("Risk per trade", "Fraction of equity risked if the stop is hit."),
    "max_position_pct":  ("Position cap", "No single position above this share of equity, "
                          "however tight the stop."),
    "max_positions":     ("Concurrent position cap", ""),
    "max_per_sector":    ("Per-sector cap", "Setups cluster — a market-wide pullback drops "
                          "a whole sector into one bucket, and ten correlated positions is "
                          "one position at ten times the size."),
    "top_n":             ("Leads published per bucket", ""),
}


# Every acronym and shorthand the system uses, with what it means AND how this
# platform uses it — the second half matters more, since a textbook definition of ATR
# does not tell you that every threshold here is expressed in ATR units.
ACRONYMS = [
    # ---- volatility and risk ----
    {"term": "ATR", "expand": "Average True Range", "group": "volatility",
     "what": "How much a stock typically moves in a day, in dollars. True range for one "
             "bar is the largest of high-low, |high - prior close|, and |low - prior "
             "close| — the last two catch GAPS, which a plain high-low misses. Averaged "
             "over 14 days.",
     "how": "The unit almost every threshold is expressed in. A $2 move is a third of a "
            "normal day on GOOG and three days of range on CRML; ATR makes a threshold "
            "portable across names. Stops are placed in ATR multiples, targets are "
            "capped at ATR x sqrt(bars), and levels within one ATR of spot are excluded "
            "as noise rather than structure.",
     "example": "GOOG 1.89% = $6.33/day; CRML 9.67% = $0.70 but a tenth of its price."},
    {"term": "ADR", "expand": "Average Daily Range", "group": "volatility",
     "what": "Mean (high - low) / close over 20 days. Simpler than ATR — it ignores gaps.",
     "how": "A sanity check on targets. A 5% objective on a 1.5% ADR name is fantasy; "
            "the two read together tell you how much of a name's movement happens "
            "overnight versus during the session.",
     "example": None},
    {"term": "R", "expand": "R-multiple", "group": "risk",
     "what": "Profit or loss measured in units of the trade's own risk. Risking $500 and "
             "making $1,000 is +2R; being stopped out is -1R.",
     "how": "The only way to compare trades of different sizes and volatilities. All "
            "expectancy in this system is quoted in R — bucket 4 runs +0.130R per trade, "
            "meaning it returns about an eighth of what it risks, per trade, on average.",
     "example": None},
    {"term": "R:R", "expand": "Reward-to-Risk ratio", "group": "risk",
     "what": "(target - entry) / (entry - stop). How much you stand to make against what "
             "you stand to lose.",
     "how": "A publication gate — leads below the configured floor are not shown. But R:R "
            "ALONE IS MEANINGLESS: it must be read against a hit rate. Breakeven hit rate "
            "is 1/(1+R:R), so a 3:1 setup must be right 25% of the time just to break "
            "even. This is why risk % is always displayed beside it — 2.5 R:R on a 22% "
            "stop and 2.5 R:R on a 3% stop are not the same trade.",
     "example": "Entry 255.22, stop 249.00, target 278.09 -> risk $6.22, reward $22.87, "
                "R:R 3.68, which needs a 21% hit rate to break even."},
    {"term": "MAE", "expand": "Maximum Adverse Excursion", "group": "risk",
     "what": "The furthest a trade goes AGAINST you before it works.",
     "how": "Used to judge whether a stop is too tight. Measured on bucket 2: eventual "
            "winners went 0.63 ATR against entry, eventual losers 1.40 ATR — a stop "
            "between the two carries information, but the winner sample was 4 trades."},

    # ---- trend and momentum ----
    {"term": "MA / SMA / DMA", "expand": "Moving Average / Simple / Day",
     "group": "trend",
     "what": "The average close over N days. '200-DMA' is the 200-day moving average.",
     "how": "The 50 and 200-day are the trend backbone. Nearly every long setup requires "
            "price above the 200-DMA with the 50 above the 200 — that gate is what "
            "separates 'a dip in an uptrend' from 'a falling knife'.",
     "example": "GOOG sits at $335.31 against a 200-DMA of $334.78 — the whole trade is "
                "that line."},
    {"term": "MACD", "expand": "Moving Average Convergence Divergence", "group": "trend",
     "what": "The gap between a fast and slow moving average, minus its own signal line. "
             "The stored value is the HISTOGRAM.",
     "how": "A trend-acceleration gate in the momentum setup. Storing the whole dict "
            "instead of the histogram once made every setup reading it silently reject."},
    {"term": "ADX", "expand": "Average Directional Index", "group": "trend",
     "what": "Trend STRENGTH from 0 to 100, with no direction. Above ~20-25 conventionally "
             "means trending; below means chopping.",
     "how": "Gates momentum_continuation — a momentum trade in a range is not a momentum "
            "trade. NVDA failed on ADX 16.5 against a floor of 20."},
    {"term": "RSI", "expand": "Relative Strength Index", "group": "oscillator",
     "what": "0-100, measuring recent gains against recent losses over 14 days. Low is "
             "conventionally 'oversold', high 'overbought'.",
     "how": "MEANS OPPOSITE THINGS BY HORIZON, which is why it is namespaced per setup: "
            "an oversold trigger at bucket 2 (<= 25, OOS-validated) and an exhaustion "
            "guard at bucket 4 (<= 72). MEASURED to add real edge at bucket 2 and NONE "
            "at bucket 3."},
    {"term": "OBV", "expand": "On-Balance Volume", "group": "volume",
     "what": "A running total that adds the day's volume on up days and subtracts it on "
             "down days. The stored value is its 20-day slope.",
     "how": "A volume-confirmation gate. BE is currently ONE gate from a lead, and that "
            "gate is a negative OBV slope — the price move is not backed by volume."},
    {"term": "CLV", "expand": "Close Location Value", "group": "bar structure",
     "what": "Where a bar closed inside its own range, from -1 (on the low) to +1 (on "
             "the high).",
     "how": "The strong-close and capitulation gates. MEASURED: essentially flat across "
            "its whole range on 5 years — it adds no detectable edge, and that finding "
            "is recorded rather than buried."},
    {"term": "RVOL", "expand": "Relative Volume", "group": "volume",
     "what": "Volume so far today against what this name normally trades BY THIS TIME OF "
             "DAY.",
     "how": "NOT YET AVAILABLE — it needs a volume-by-time-of-day curve from 1-minute "
            "history, which is not ingested. The current intraday volume signal assumes "
            "volume accrues LINEARLY through the session, so it flags every normal open "
            "as a surge. This is why intraday buckets 0-1 produce nothing."},

    # ---- valuation ----
    {"term": "P/E", "expand": "Price to Earnings", "group": "valuation",
     "what": "Share price divided by earnings per share.",
     "how": "A value factor in buckets 6-7, ranked WITHIN SECTOR so 'cheap' does not "
            "just mean 'is a bank'. Zero is treated as MISSING, not cheap — 552 of 1,905 "
            "names arrive with pe = 0 and none negative, i.e. loss-makers stored as zero. "
            "Left as-is, every loss-making company would rank as infinitely cheap."},
    {"term": "P/B", "expand": "Price to Book", "group": "valuation",
     "what": "Price against book value (assets minus liabilities).",
     "how": "Value factor, sector-neutralised."},
    {"term": "P/S", "expand": "Price to Sales", "group": "valuation",
     "what": "Price against revenue per share.",
     "how": "Value factor. Useful where earnings are negative and P/E is undefined."},
    {"term": "PEG", "expand": "Price/Earnings to Growth", "group": "valuation",
     "what": "P/E divided by the earnings growth rate — value adjusted for growth.",
     "how": "Value factor in bucket 7."},
    {"term": "EV/EBITDA", "expand": "Enterprise Value to EBITDA", "group": "valuation",
     "what": "Whole-company value (equity + debt - cash) against earnings before "
             "interest, tax, depreciation and amortisation.",
     "how": "Capital-structure-neutral valuation, so a debt-heavy and a debt-free company "
            "can be compared."},
    {"term": "ROE", "expand": "Return on Equity", "group": "quality",
     "what": "Net income divided by shareholder equity — how efficiently a company turns "
             "capital into profit.",
     "how": "A quality factor in buckets 5-7. Unlike the ratios above, ZERO and NEGATIVE "
            "are real values here and are kept."},
    {"term": "EPS", "expand": "Earnings Per Share", "group": "quality",
     "what": "Profit attributable to each share.",
     "how": "Used as growth: next-year estimate against current EPS. AMZN's biggest "
            "single drag in the position model is eps_growth at -0.87."},

    # ---- measurement and validation ----
    {"term": "IC", "expand": "Information Coefficient", "group": "validation",
     "what": "The cross-sectional rank correlation between a factor's value today and "
             "forward return over the next N days. Computed per date, giving a time "
             "series. +1 is perfect, 0 is no relationship.",
     "how": "The only way to ask whether a metric carries information, independent of any "
            "setup or threshold. Realistic equity factors run 0.02-0.05. EVERY factor in "
            "this library measures 0.005-0.023 — the library is weak, and that is stated "
            "rather than hidden."},
    {"term": "ICIR", "expand": "Information Coefficient Information Ratio",
     "group": "validation",
     "what": "mean(IC) / std(IC) — the CONSISTENCY of a factor's relationship rather than "
             "its size. A factor averaging 0.02 every day beats one averaging 0.05 in "
             "wild swings.",
     "how": "The quality metric for a factor. ~0.5 is respectable; every factor here "
            "measures ~0.1."},
    {"term": "OOS", "expand": "Out-of-Sample", "group": "validation",
     "what": "Measured on data that was NOT used to choose the parameter.",
     "how": "The bar for any change. A threshold chosen on the data it is judged on is "
            "fitted, not calibrated. Only two thresholds in this system are OOS-validated: "
            "volume_dryup <= 0.60 and bucket-2 rsi <= 25, both chosen independently by all "
            "5 walk-forward folds."},
    {"term": "expectancy", "expand": "Expected R per trade", "group": "validation",
     "what": "hit_rate x avg_win_R - (1 - hit_rate) x avg_loss_R. What one trade returns "
             "on average, in units of its own risk.",
     "how": "The number that decides whether a setup is worth running. Bucket 4 measures "
            "+0.130R on 1,149 resolved leads; buckets 2 and 3 sit near zero."},
    {"term": "walk-forward", "expand": "Purged walk-forward validation",
     "group": "validation",
     "what": "Fit on one window, measure on the NEXT, repeatedly — with a purge and "
             "embargo between them because forward returns overlap and adjacent windows "
             "leak.",
     "how": "How every threshold change is tested. It has reversed four proposed changes "
            "so far, including two that had already passed a simpler split."},

    # ---- market and data ----
    {"term": "SPY", "expand": "S&P 500 ETF", "group": "market",
     "what": "The benchmark this system measures relative strength against.",
     "how": "rs_spy is a name's 63-day return minus SPY's. A name rising WITH the market "
            "is beta, not momentum — that gate is what makes momentum_continuation a "
            "momentum setup. It was silently null across all 5,936 tickers until an empty "
            "benchmark table was found and repaired."},
    {"term": "EOD", "expand": "End of Day", "group": "market",
     "what": "The daily open/high/low/close/volume bar, published after the close.",
     "how": "The system's primary data. The nightly ingests the PRIOR session, so leads "
            "each morning are computed from yesterday's close — correct for trading today."},
    {"term": "VWAP", "expand": "Volume-Weighted Average Price", "group": "intraday",
     "what": "The average price paid through a session, weighted by volume at each price.",
     "how": "An intraday signal (buckets 0-1). NOT PRODUCTION-READY: the current "
            "calculation includes every print, while exchange VWAP excludes certain trade "
            "conditions — so it does not match what a broker shows."},
    {"term": "ORB", "expand": "Opening Range Breakout", "group": "intraday",
     "what": "A break above or below the high/low of the first 30 minutes.",
     "how": "An intraday signal that requires a 09:30 start. It is DISARMED on a "
            "mid-session connect rather than computing a meaningless range from whenever "
            "the socket happened to attach."},
    {"term": "regime", "expand": "Market regime", "group": "market",
     "what": "Trend (price vs the 200-day MA) crossed with volatility (realised vol vs "
             "its expanding median), giving up/low, up/high, down/low, down/high.",
     "how": "Stamped on every lead. Factor orientation can depend on it — but only "
            "ma_cross survived walk-forward validation; three other candidates derived "
            "the OPPOSITE sign out of sample and were reverted."},
]

# Professional metrics added 2026-09-08 after auditing the library against what a desk
# expects. The gaps were RISK, TREND QUALITY, MONEY FLOW and LIQUIDITY.
METRIC_DOCS.update({
    "beta": {"label": "Beta vs SPY", "group": "risk",
             "what": "Sensitivity to the benchmark: cov(name, SPY) / var(SPY) over 252 days.",
             "why": "The most-used risk number on a desk and previously absent. A 2-ATR "
                    "stop on a 0.5-beta name and a 2.0-beta name are different risks at "
                    "identical ATR. Universe median 0.89; CRML runs 4.24. MEASURED "
                    "2026-09-08: ICIR -0.03, i.e. no return signal — which is the "
                    "EXPECTED result. Beta is a risk measure and is kept for sizing, "
                    "not ranking."},
    "realized_vol": {"label": "Realised volatility", "group": "risk",
                     "what": "Annualised standard deviation of close-to-close returns over 20 days.",
                     "why": "NOT the same as ATR. ATR averages daily RANGES and includes "
                            "gaps; realised vol is the dispersion of returns, which is what "
                            "risk models and option prices use. Universe median 36% against "
                            "an annualised ATR of 55% — the gap IS the gap risk."},
    "vol_percentile": {"label": "Volatility percentile", "group": "risk",
                       "what": "Where current 20-day volatility sits in its own 252-day history.",
                       "why": "Absolute volatility says little — 30% is calm for a biotech "
                              "and extreme for a utility. Near zero is the quiet that "
                              "precedes expansion. MEASURED 2026-09-08: -0.016 at 63d, "
                              "ICIR -0.25, hit rate 62% — quiet names outperform, the "
                              "low-volatility anomaly showing up in percentile form."},
    "downside_vol": {"label": "Downside volatility", "group": "risk",
                     "what": "Annualised deviation of NEGATIVE returns only, over 60 days.",
                     "why": "Investors do not dislike upside dispersion. Separates a name "
                            "volatile because it rises in bursts from one that collapses."},
    "max_drawdown": {"label": "Max drawdown (1y)", "group": "risk",
                     "what": "Deepest peak-to-trough fall over 252 days, as a negative fraction.",
                     "why": "How much pain the name has actually inflicted. Position sizing "
                            "should respect it and ATR cannot tell you."},
    "drawdown_from_high": {"label": "Drawdown from high", "group": "risk",
                           "what": "Current distance below the running 252-day high.",
                           "why": "Where the name sits in its own cycle right now, as "
                                  "opposed to how bad it has ever been."},
    "trend_slope": {"label": "Trend slope (annualised)", "group": "trend quality",
                    "what": "Least-squares slope of LOG price against time over 63 days, annualised.",
                    "why": "A compounding rate, comparable across price levels. "
                           "MEASURED 2026-09-08: no edge on its own (ICIR -0.05). Use "
                           "trend_r2 for the quality read instead."},
    "trend_r2": {"label": "Trend R-squared", "group": "trend quality",
                 "what": "Goodness of fit of that regression: 1 is a perfectly straight "
                         "trend, 0 is noise.",
                 "why": "ma_cross says a trend EXISTS; this says whether it is orderly or "
                        "a stagger. Two names with identical 50/200 spreads can be "
                        "completely different trades and only this distinguishes them. "
                        "MEASURED 2026-09-08: IC +0.005 at 21d but PERFECTLY monotone "
                        "across quintiles (1.00) — weak, and consistent."},
    "ma200_slope": {"label": "200-DMA slope", "group": "trend quality",
                    "what": "21-day rate of change of the 200-day moving average.",
                    "why": "The trend template checks the 200-DMA is rising; this exposes "
                           "BY HOW MUCH, so a flattening trend differs from an "
                           "accelerating one. MEASURED 2026-09-08: +0.014 at 63d, ICIR "
                           "0.13, the best of the trend-quality additions. Note it is "
                           "0.85 correlated with ma_cross."},
    "plus_di": {"label": "+DI", "group": "trend quality",
                "what": "The upward directional component of ADX.",
                "why": "ADX gives strength with NO direction, so a strong downtrend and a "
                       "strong uptrend look identical. The platform gated on ADX alone and "
                       "could not tell them apart. MEASURED 2026-09-08: the whole DI "
                       "family is 0.83-0.91 correlated with plain RSI — it is RSI "
                       "wearing a trend label, and carries no independent signal."},
    "minus_di": {"label": "-DI", "group": "trend quality",
                 "what": "The downward directional component of ADX.", "why": "See +DI."},
    "di_spread": {"label": "DI spread", "group": "trend quality",
                  "what": "+DI minus -DI. Positive means buyers are in control.",
                  "why": "The directional read ADX discards, in one number."},
    "bb_width": {"label": "Bollinger width", "group": "volatility",
                 "what": "Band width as a fraction of the middle band — the SQUEEZE measure.",
                 "why": "The platform stored %B (position INSIDE the bands) but not width. "
                        "%B cannot tell a coiled spring from a wide drifting range, and the "
                        "squeeze is the setup. MEASURED 2026-09-08: IC -0.017 at 21d, "
                        "and its quintile means run the OPPOSITE way (+1.25, perfectly "
                        "monotone). Both are true — most wide-band names slightly "
                        "underperform while the few that win, win big. A lottery-shaped "
                        "payoff: rank on it and size on it are different trades."},
    "squeeze_pct": {"label": "Squeeze percentile", "group": "volatility",
                    "what": "Where band width sits in its own 126-day history.",
                    "why": "A width of 8% means nothing alone. Near zero is the classic "
                           "volatility-contraction precursor. MEASURED 2026-09-08: no "
                           "edge (ICIR -0.10). The contraction story is not visible in "
                           "forward returns at 1/5/21/63 days."},
    "mfi": {"label": "Money Flow Index", "group": "volume",
            "what": "Volume-weighted RSI, 0-100, over 14 days.",
            "why": "RSI counts up and down days equally whether they came on heavy or light "
                   "volume. MFI weights each by dollar flow, which separates real "
                   "accumulation from drift. MEASURED 2026-09-08: no edge (ICIR 0.05), "
                   "and 0.78 correlated with RSI."},
    "cmf": {"label": "Chaikin Money Flow", "group": "volume",
            "what": "Volume weighted by WHERE in its range each bar closed, over 20 days.",
            "why": "Positive means bars close in their upper halves on volume. OBV only "
                   "knows whether the close was up or down; this knows how convincingly. "
                   "MEASURED 2026-09-08: +0.013 at 1 day, ICIR 0.15, monotone quintiles "
                   "(1.00) — the best of the money-flow additions, and short-horizon."},
    "up_down_vol": {"label": "Up/down volume ratio", "group": "volume",
                    "what": "Volume on up days divided by volume on down days, over 50 days.",
                    "why": "Above 1 means the name trades more heavily when it rises — a "
                           "long-standing accumulation measure. MEASURED 2026-09-08: no "
                           "edge (ICIR 0.04)."},
    "amihud": {"label": "Amihud illiquidity", "group": "liquidity",
               "what": "Mean |return| per dollar of volume, scaled — price impact per unit traded.",
               "why": "An established cross-sectional factor (Amihud 2002). MEASURED "
                      "2026-09-08 AND WITHDRAWN: it scored the best IC in the library "
                      "(+0.036 at 63d, ICIR 0.34, monotone quintiles) and it is an "
                      "illusion — amihud is -0.947 rank-correlated with "
                      "log(dollar_volume), and neutralised against it the IC falls to "
                      "-0.002 (ICIR -0.02). It adds NOTHING over dollar volume and is "
                      "on no horizon. Kept as a liquidity read only."},
    "turnover": {"label": "Turnover", "group": "liquidity",
                 "what": "Average daily volume as a fraction of shares outstanding.",
                 "why": "Dollar volume says whether YOU can trade it; turnover says how much "
                        "of the company changes hands, which is comparable across price "
                        "levels. Universe median 1.05%/day."},
    "dist_52w_high": {"label": "Distance to 52w high", "group": "position",
                      "what": "How far below the 52-week high, as a fraction.",
                      "why": "pct_52w gives position WITHIN the range but not how far either "
                             "edge is. A name at 0.5 could be 5% from both edges or 40%. "
                             "MEASURED 2026-09-08: rank-correlated 1.00 with "
                             "drawdown_from_high — the SAME number under two names, "
                             "pending a decision on which to drop."},
    "dist_52w_low": {"label": "Distance to 52w low", "group": "position",
                     "what": "How far above the 52-week low.",
                     "why": "MEASURED 2026-09-08: +0.025 at 63d, ICIR 0.22, quintile "
                            "monotonicity 0.90 — the strongest of the position "
                            "additions, and unlike dist_52w_high it is NOT a duplicate "
                            "(0.36 against drawdown_from_high)."},
    "higher_highs": {"label": "Higher highs net count", "group": "structure",
                     "what": "Swing highs minus swing lows over 20 days.",
                     "why": "A structural trend read no moving average captures: price can "
                            "sit above its 200-DMA while making lower highs."},
    "rs_industry": {"label": "Relative strength vs industry", "group": "relative",
                    "what": "63-day return minus the industry-peer average.",
                    "why": "162 industries against 11 sectors — far finer. Separates a "
                           "semiconductor from a software name that share 'Technology'. "
                           "Industries with fewer than 5 members fall back to nothing, "
                           "since a 2-name peer group is the name itself."},
})

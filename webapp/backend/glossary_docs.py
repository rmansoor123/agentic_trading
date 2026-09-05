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
                      "what": "20-day average of close x volume.", "why": "Liquidity gate."},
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

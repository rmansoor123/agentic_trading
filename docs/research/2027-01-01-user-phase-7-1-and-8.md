# Phase 7.1 and Phase 8 MVP — Adaptive Trading Intelligence and Opportunity Selection

Act as a senior quantitative researcher, professional trading systems architect, portfolio manager and software engineer.

Review the existing Agentic Trading Platform, Phase 6.1 and Phase 7 implementations, research reports and previously established architecture.

Our objective is to build a platform capable of consistently discovering, evaluating and managing potentially profitable trading opportunities. We now have sufficient infrastructure to start concentrating on improving economic outcomes rather than continually expanding infrastructure.

Do not undertake a major architectural redesign. Reuse existing intelligence engines, research laboratories, Opportunity Board, data integrations and paper-trading capabilities.

## Part 1 — Phase 7.1 mandatory corrections

An independent audit identified the following defects.

### 1.1 Untrustworthy prices entering portfolio accounting

The trade follower can classify a trade as DOUBT and assign no valid return, while retaining its exit price and exit date. Portfolio accounting can subsequently recognize that exit and realize a profit.

A synthetic test reproduced an increase from $200,000 to $201,193.50 despite the underlying trade having no trustworthy return.

Requirements:

- Prevent unresolved or doubtful trades from generating recognized realized P&L.
- Preserve outstanding exposure, tied-up capital and unresolved positions appropriately.
- Distinguish valid settlements, unresolved positions, stale valuations and corrected observations.
- Ensure historical portfolio simulation and forward paper trading follow consistent rules.
- Rerun affected research and quantify changes.

### 1.2 Paper portfolio history and capital continuity

The paper portfolio currently reconstructs its account using a limited recent opportunity history. Older trades can age out, causing accumulated profits or losses to disappear and starting capital to be reset.

Requirements:

- Maintain durable portfolio cash, holdings, fills, realized P&L, unrealized P&L and daily equity.
- Preserve historical results when opportunities age out.
- Retain immutable allocation decisions and simulated fill quantities.
- Separate opportunity-level hypothetical trades, shadow variants and actual capital-constrained paper portfolios.
- Apply data corrections transparently without silently rewriting historical decisions.
- Test portfolio continuity over at least 100 trading sessions, including overlapping opportunities, price corrections, halts and unresolved positions.

### 1.3 Strategy validation and promotion

Strengthen the validation process so that successful completed trades alone cannot establish a validated strategy.

Include:

- Opportunity-level economic returns.
- Number of qualifying, filled, unfilled, unresolved and completed trades.
- Independent forward sample size and effective sample size.
- Net portfolio performance after costs.
- Benchmark comparison.
- Drawdown and risk-adjusted returns.
- Data completeness.
- Exact strategy, model, execution and cost versions.

Do not automatically promote strategies to live trading.

### 1.4 Trade plan and UI integrity

- Preserve original entry instructions for continuing opportunities.
- Distinguish original signal price, proposed entry, simulated fill and current price.
- Correct broken stock research links in the Opportunity Board.
- Remove unnecessary dependencies that prevent the Board from loading when unrelated intelligence is unavailable.
- Maintain existing page structure.

Complete these corrections with regression tests before relying on the affected profitability results.

---

# Part 2 — Phase 8: Adaptive Market Regime Intelligence

## 2.1 Build a hierarchical regime classification

Evaluate market conditions across three levels.

### Market level

Identify:

- Strong bullish trend.
- Weak bullish trend.
- Range-bound or choppy market.
- Weak bearish trend.
- Strong bearish trend.
- High-volatility stress.
- Recovery or regime transition.

Use existing point-in-time data where available:

- Index trends and slopes.
- Trend persistence.
- Market breadth.
- Realized volatility and volatility changes.
- Momentum dispersion.
- Relative performance of major market segments.

### Sector and industry level

Identify:

- Emerging leadership.
- Established leadership.
- Accelerating strength.
- Deteriorating leadership.
- Emerging weakness.
- Recovery.
- Divergence from the broader market.

### Individual stock level

Identify:

- Trend direction and strength.
- Relative strength against the market and industry.
- Relative strength acceleration or deterioration.
- Volatility compression and expansion.
- Accumulation and distribution proxies.
- Breakout, pullback, reversal and consolidation states.
- Existing wave lifecycle states.
- Available catalyst information.

Represent regime uncertainty explicitly. Do not force classification where evidence is insufficient.

## 2.2 Market regime transitions

We are particularly interested in detecting changes early.

Identify potential transitions such as:

- Bearish to bullish.
- Consolidation to expansion.
- Weak sector to emerging leadership.
- Stock underperformance to relative strength.
- Distribution to potential accumulation.
- Momentum deterioration to recovery.

Distinguish confirmed transitions from forming transitions.

Validate whether transition signals provide meaningful lead time rather than merely identifying moves that have already occurred.

---

# Part 3 — Adaptive Strategy Selection

Build a capability that evaluates which existing trading strategies are historically more suitable under different market, sector and stock conditions.

Examples of research hypotheses:

| Strategy | Condition to investigate |
|---|---|
| Momentum | Persistent bullish trend and broad participation |
| Trend pullback | Established leadership with temporary weakness |
| Breakout | Compression followed by expansion and relative strength |
| Emerging wave | Improving stock and sector strength before ignition |
| Mean reversion | Range-bound conditions and excessive short-term movement |
| Reversal | Deteriorating previous trend followed by confirmed recovery |
| Catalyst continuation | Sustained repricing after a material event |
| Short strategies | Downside market or industry conditions, with realistic borrow constraints |

These are hypotheses, not predetermined profitable rules.

For each strategy and holding period:

- Measure unconditional performance.
- Measure performance under a small number of predefined conditions.
- Quantify the incremental value of the condition.
- Measure the opportunity cost from excluding trades.
- Report trade frequency, coverage and portfolio results.
- Identify conditions associated with poor performance.
- Determine when the system should abstain.

Initially prioritize long-only research. Keep short strategies in a separate research and simulated-trading track.

Do not implement hundreds of arbitrary combinations or optimize thresholds until a desired result appears.

---

# Part 4 — Wave Intelligence Enhancement

This is a high-priority capability for the platform owner.

The existing research suggests that approximately 40% of identified waves do not develop. Improve the system's ability to distinguish potentially successful waves from unsuccessful formations.

Investigate:

1. Relative strength inflection before wave formation.
2. Sector leadership and industry participation.
3. Volatility compression followed by expansion.
4. Accumulation and sustained volume characteristics.
5. Catalyst-driven repricing.
6. Failed breakout recovery.
7. Market and industry alignment.
8. Trend acceleration from a low starting point.

Separate the following prediction objectives:

- Probability of a meaningful movement.
- Probability of its direction.
- Probability of successful ignition.
- Potential remaining movement after detection.
- Expected time horizon.
- Downside risk.
- Probability of reaching a target before invalidation.

Evaluate 5, 10, 21, 42 and 63-session horizons, emphasizing 21, 42 and 63 sessions.

Include successful waves, failed formations, missed waves and matched control stocks.

Measure precision, recall, top-10 and top-20 lead quality, detection delay, remaining executable return, adverse excursion and net simulated returns.

Do not use future wave completion information in historical signal generation.

---

# Part 5 — High-Priority Quantitative Research

Focus this MVP on four research tracks.

### Track A — Momentum

Investigate the previously promising 63-session momentum portfolio.

Compare:

- Existing momentum ranking.
- Market-conditioned momentum.
- Sector-conditioned momentum.
- Residual momentum.
- Volatility-adjusted momentum.

Determine whether the historical returns represent incremental stock-selection value or primarily market and factor exposure.

### Track B — Emerging waves

Evaluate whether additional qualifications improve the precision and economic performance of early-wave opportunities.

### Track C — Compression and expansion

Compression has demonstrated some ability to identify movement magnitude, but not direction.

Investigate whether combining it with independent directional evidence improves opportunity selection.

### Track D — Breakout confirmation

Continue evaluating immediate entry, delayed confirmation and retest variants.

Measure false-breakout avoidance against the cost of missing successful breakouts.

Register a small set of hypotheses before running experiments.

---

# Part 6 — Adaptive Opportunity Board

Enhance the existing Opportunity Board. Do not create a duplicate dashboard.

Each opportunity should clearly show:

- Stock and direction.
- Applicable trading persona.
- Strategy and holding horizon.
- Market and sector regime.
- Wave lifecycle stage, if applicable.
- Opportunity rank within comparable candidates.
- Evidence supporting the opportunity.
- Conflicting evidence.
- Entry readiness.
- Trigger and invalidation conditions.
- Expected holding period.
- Historical performance under comparable conditions.
- Risk and liquidity considerations.
- Research, paper-trading or validated status.
- Why the opportunity is ranked above or below alternatives.

Provide separate views for:

- Ready opportunities.
- Approaching entry.
- Forming opportunities.
- Deteriorating or invalidated opportunities.

Allow the user to see the strongest candidates without requiring them to navigate dozens of pages.

Do not force a minimum number of trading leads.

---

# Part 7 — Research and Validation Requirements

For every proposed intelligence enhancement:

1. Use point-in-time data.
2. Register the hypothesis and evaluation methodology before testing.
3. Compare against simple, executable baselines.
4. Account for overlapping trades and correlated signals.
5. Use appropriate walk-forward testing, with purging where necessary.
6. Report net absolute returns and excess returns separately.
7. Include realistic transaction costs, slippage and borrowing assumptions.
8. Report portfolio-level performance and drawdown.
9. Apply appropriate statistical corrections.
10. Distinguish historical discovery, consistency checks and genuinely unseen forward testing.
11. Include positive, negative and null synthetic controls where appropriate.
12. Preserve negative and inconclusive research findings.

Do not treat failure to beat a benchmark as proof that a strategy is incapable of producing profits. Equally, do not treat positive historical returns as proof of a durable trading edge.

---

# Part 8 — Keep This an MVP

Do not introduce:

- New expensive data providers.
- New order-flow or options integrations.
- Complex deep-learning infrastructure.
- Additional asset classes.
- Real-money automated execution.
- A major UI redesign.
- Large-scale unrestricted parameter optimization.

These are future roadmap items.

Reuse the current EODHD, Schwab, research and intelligence infrastructure.

---

# Deliverables

1. Phase 7.1 correction report with before-and-after evidence.
2. Phase 8 adaptive intelligence MVP.
3. Market, sector and stock regime classification.
4. Strategy-condition suitability research.
5. Enhanced wave qualification research.
6. Summary of quantitative experiments and economic results.
7. Updated Opportunity Board with actionable research and paper-trading leads.
8. Regression tests and reproducible research scripts.
9. Documentation of implemented capabilities, limitations and deferred enhancements.
10. A detailed PHASE_8_REPORT.md published to GitHub.

Provide representative actual opportunity outputs from the running system.

The primary success criterion is improved, measurable opportunity selection and trustworthy economic evaluation — not the number of new features, tests or strategies implemented.

Do not fabricate profitable results. If evidence remains inconclusive, clearly identify why and recommend the next economically meaningful experiment.

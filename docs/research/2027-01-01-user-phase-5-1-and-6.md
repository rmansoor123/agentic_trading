<!-- The user's request, word for word. -->

# Phase 5.1 and Phase 6 — Alpha Discovery and Trading Lead Intelligence MVP

Act as a senior quantitative researcher, professional trading systems architect, portfolio risk specialist, machine learning scientist and software engineer.

Your responsibility is not simply to implement strategies or increase platform sophistication. Your primary objective is to evolve this platform into a system capable of identifying, ranking, validating and continuously improving potentially profitable trading opportunities across multiple trading personas and market conditions.

We now have sufficient foundational infrastructure. Prioritize delivering usable trading intelligence over further architectural expansion.

Review the existing implementation before writing new code. Reuse existing engines, data, features, research infrastructure, APIs and UI components wherever appropriate.

## 1. Phase 5.1 — Mandatory corrective release

An independent audit of Phase 5 identified the following issues. Correct these before proceeding.

1. **Invalid outcome accounting:** The quantitative forward-testing evaluator counts finite returns from doubtful or unreliable price records as completed trades. Apply consistent outcome validity rules across historical research, wave research, forward testing and performance evaluation.

2. **Premature cohort completion:** The forward-testing scheduler can mark an entire date/horizon cohort as completed when only some securities have settled. Track settlement at the individual security and horizon level. Continue evaluating unresolved outcomes.

3. **Incorrect wave portfolio construction:** The portfolio simulator converts bullish and bearish qualification scores into a single ranking. This can introduce short positions in exclusively bullish candidates. Maintain independent bullish and bearish eligibility, ranking and portfolio construction. Abstain instead of filling arbitrary quotas.

4. **Missing model deployment:** Include the researched five-day logistic relative-outperformance model in prospective forward testing.

5. **Missing horizons:** Support 5, 10, 21, 42 and 63 trading sessions consistently across quantitative research, Wave Intelligence, lead generation and forward testing.

6. **Concentration risk:** Implement configurable single-security, sector, gross exposure, net exposure, liquidity and portfolio concentration limits. Treat short-borrow availability and estimated borrowing costs explicitly.

7. **Forward-testing integrity:** Clearly distinguish immutable prospective paper-trading records from retrospectively reconstructed simulations. Preserve existing records and version any corrections.

8. **Research-production parity:** Verify that historical and nightly production implementations produce consistent scores, qualifications and rankings using the same information available at the same time.

For every correction:
- Reproduce the defect using a regression test.
- Implement the correction.
- Verify that the test passes.
- Quantify its impact on previous findings where feasible.

Do not undertake another major infrastructure redesign.

## 2. Phase 6 — Alpha Discovery and Trading Lead Intelligence

Build modular intelligence engines that help detect emerging trading opportunities beyond conventional technical strategies.

### Priority 0 — Implement in this release

| Engine | Required intelligence |
|---|---|
| Relative Strength Inflection Intelligence | Changes and acceleration in stock strength relative to the market, sector, industry and comparable securities; resilience during market weakness; emerging leadership; multi-horizon relative strength divergence |
| Compression and Expansion Intelligence | Volatility contraction, ATR compression, tight trading ranges, volume contraction, breakout initiation, abnormal volume expansion and failed breakouts |
| Catalyst Repricing Intelligence | Earnings surprises, guidance changes, abnormal price reactions, post-earnings drift, catalyst persistence and changes in market expectations, wherever timestamped data is available |
| Sector and Leadership Intelligence | Sector rotation, industry leadership, improving market breadth, emerging leaders, leadership persistence and diffusion of strength across related securities |

### Priority 1 — Design interfaces and retain in the backlog

- Accumulation and Distribution Intelligence.
- Change-Point Intelligence.
- Fundamental Acceleration Intelligence.
- Reversal and Exhaustion Intelligence.
- Supply and Demand Imbalance Intelligence.
- Institutional Positioning Intelligence.
- Options and Order Flow Intelligence.
- Macro and Cross-Asset Intelligence.
- Market Stress and Liquidity Intelligence.
- Historical Pattern and Analog Intelligence.

Do not implement all backlog capabilities in this release.

For each P0 intelligence engine, provide:

- Clearly defined economic or behavioral hypothesis.
- Input features and data requirements.
- Point-in-time feature availability.
- Directional and movement-potential signals.
- Signal strength, persistence and acceleration.
- Confidence and data coverage.
- Supporting and contradicting evidence.
- Historical performance.
- Applicable trading personas and holding periods.
- Failure and invalidation conditions.
- Explainable outputs.
- Independent forward-testing integration.

Use existing EODHD and Schwab integrations wherever possible. Identify data limitations explicitly. Do not purchase additional data or create new external dependencies without approval.

## 3. Intelligence Fusion Engine

Build an intelligence fusion engine that determines when multiple complementary capabilities support an opportunity.

For example, an emerging bullish opportunity may include:

- Improving market-relative strength.
- Improving sector-relative strength.
- Recent volatility compression.
- Initial breakout and volume expansion.
- Positive catalyst repricing.
- Supportive market conditions.
- Early-stage wave formation.

Do not assume that every intelligence capability contributes independently.

The fusion engine must:

- Identify complementary and redundant signals.
- Detect conflicting evidence.
- Measure incremental predictive value through ablation studies.
- Account for market regime and security characteristics.
- Evaluate signal persistence and freshness.
- Separate directional conviction from movement potential.
- Incorporate liquidity, risk and entry readiness.
- Compare simple combination rules against learned models.
- Avoid interpreting arbitrary numerical scores as calibrated probabilities.

Evaluate individual intelligence engines, combinations of engines and combinations with existing strategies.

Do not automatically assume that a more complex model is superior.

## 4. Wave Intelligence 4.0

Enhance the existing Wave Intelligence implementation rather than rebuilding it.

The objective is to identify stocks capable of generating comparatively large returns over different horizons, particularly during early formation and ignition.

Support:

| Wave type | Horizon |
|---|---|
| Short-term wave | 5–10 trading sessions |
| Medium-term wave | 21–42 trading sessions |
| Extended wave | 63 trading sessions |

Preserve extensibility for shorter intraday and longer structural waves.

Implement and evaluate wave lifecycle states:

1. Formation.
2. Ignition.
3. Acceleration.
4. Continuation.
5. Deceleration.
6. Exhaustion.
7. Failure or reversal.

For each wave candidate, independently estimate or characterize:

- Absolute movement potential.
- Market-relative movement potential.
- Sector-relative movement potential.
- Volatility-adjusted movement potential.
- Directional likelihood.
- Expected duration.
- Probability of continuation.
- Remaining movement potential.
- Maximum favorable and adverse excursion.
- Entry readiness.
- Target-before-stop likelihood.
- Failure and invalidation risk.

Define significant moves using multiple predefined measures, including absolute returns, relative returns and volatility-adjusted returns.

Do not use one fixed percentage threshold for every stock and horizon.

### Wave research requirements

Study historical large movers and identify characteristics that were observable before their moves.

Include:

- Successful waves.
- Failed formations.
- False breakouts.
- Stocks that displayed similar characteristics but never developed into waves.
- Matched comparison groups.
- Different market and sector environments.

Measure how early waves were identified and how much executable return remained after identification.

Evaluate top-5, top-10, top-20, top-50 and top-100 candidate lists.

The goal is not merely to maximize wave recall. Improve precision, directional accuracy, entry timing and economic outcome.

## 5. Trading Lead Intelligence — Primary Phase 6 deliverable

Build or enhance a centralized Trading Opportunity Board that produces actionable but evidence-qualified research and paper-trading candidates.

Initially prioritize:

- Swing traders.
- Momentum traders.
- Position traders.

Preserve interfaces for future day-trading, scalping and long-term investor enhancements.

Each opportunity should provide:

- Security and company name.
- Trading persona.
- Expected holding horizon.
- Opportunity type.
- Long or short thesis.
- Wave lifecycle stage.
- Opportunity ranking and its interpretation.
- Supporting intelligence engines.
- Supporting trading strategies.
- Contradicting evidence.
- Catalyst information.
- Market and sector context.
- Entry trigger or entry zone.
- Invalidation condition.
- Potential target or movement range, with assumptions.
- Risk-reward characteristics.
- Liquidity and transaction cost considerations.
- Historical evidence for comparable opportunities.
- Data freshness and coverage.
- Explanation of why the opportunity is appearing now.
- Forward-testing status.

Organize opportunities into categories such as:

- Emerging waves.
- High-quality momentum.
- Trend continuation.
- Breakout candidates.
- Compression-expansion candidates.
- Catalyst-driven opportunities.
- Sector leaders.
- Relative strength inflections.
- Pullback opportunities.
- Potential reversals.
- Watchlist candidates.

Use existing strategy and intelligence capabilities for categories that do not require new P0 engines.

Do not manufacture opportunities simply to populate the interface.

### Evidence classification

Every opportunity must be classified as one of:

1. **Observation:** Interesting behavior without sufficient supporting evidence.
2. **Research candidate:** Supported by defined research hypotheses.
3. **Paper-trading candidate:** Meets predefined prospective evaluation criteria.
4. **Validated candidate:** Meets predefined historical and independent forward-validation criteria.
5. **Invalidated:** The original opportunity thesis has failed.

Do not suppress all research candidates merely because a strategy family has failed to establish statistically significant alpha.

At the same time, do not represent unvalidated research candidates as proven profitable trading signals.

## 6. Quantitative research enhancements

Continue investigating the five existing factor families:

- Momentum.
- Residual momentum.
- Reversal.
- Earnings drift.
- Sector rotation.

Prioritize further investigation of long-only momentum, short-horizon earnings drift and logistic relative-outperformance models because the previous research showed potentially useful characteristics.

Investigate whether their effectiveness changes conditionally based on:

- Market regime.
- Industry and sector.
- Volatility.
- Liquidity.
- Market capitalization.
- Catalyst presence.
- Relative strength.
- Holding horizon.
- Wave stage.
- Entry and exit methodology.

Evaluate complementary combinations of quantitative factors and the new intelligence engines.

Do not judge long-only opportunities as failures solely because the corresponding short portfolio is unprofitable.

Separate:

- Absolute profitability.
- Benchmark-relative profitability.
- Risk-adjusted profitability.
- Predictive ranking quality.
- Executability.
- Portfolio contribution.

## 7. Research and testing principles

The objective is to discover genuine trading advantages, not manipulate tests until strategies appear profitable.

Do not:

- Introduce look-ahead bias.
- Introduce survivorship bias.
- Tune thresholds repeatedly against the same validation period.
- Treat previously inspected historical periods as untouched validation.
- Cherry-pick successful trades.
- Exclude failed or unresolved opportunities without explicit justification.
- Force a fixed number of trades.
- Assume that all shortlisted candidates are equally attractive.
- Conclude that entire strategy families are unprofitable based on one rule implementation.
- Introduce arbitrary model complexity without demonstrated incremental value.

Use predefined hypotheses, appropriate walk-forward evaluation, realistic trading costs, risk constraints, relevant benchmarks and prospective paper testing.

Compare results against:

- Random selection.
- Simple momentum.
- Relative strength.
- Conventional breakout rules.
- Volatility-based selection.
- Market and sector benchmarks.
- Existing platform models.

Evaluate the following metrics:

| Category | Metrics |
|---|---|
| Discovery | Precision, recall, top-K lift, false positives |
| Prediction | Rank correlation, directional accuracy, probability calibration |
| Wave timing | Detection lead time, remaining movement, continuation rate |
| Trading | Net expectancy, win rate, profit factor, target-before-stop |
| Risk | Drawdown, maximum adverse excursion, concentration, tail risk |
| Portfolio | Annualized return, Sharpe, Sortino, turnover, exposure |
| Robustness | Performance across regimes, sectors, periods and liquidity groups |
| Incremental value | Ablation studies and improvement over simpler models |
| Forward testing | Mature cohort results, unresolved outcomes, paper-account performance |

A profitable historical backtest is not a mandatory software delivery criterion. Honest, reproducible and meaningful research is mandatory.

## 8. Continuous learning and feedback

Create a feedback loop that enables the platform to learn from:

- Successful trading leads.
- Unsuccessful trading leads.
- Missed large movers.
- False wave formations.
- Incorrect directional predictions.
- Poor entry timing.
- Premature exits.
- Market regime changes.
- Conflicting intelligence signals.

Record the original features, signals, rankings, explanations, model versions and subsequent outcomes.

Do not automatically retrain or promote models based on short-term results. Maintain versioned candidate models and explicit promotion criteria.

## 9. MVP scope constraints

We want to see value from the platform soon.

Therefore:

- Fix Phase 5.1 defects first.
- Deliver the four P0 intelligence engines incrementally.
- Integrate them into existing systems.
- Deliver the daily opportunity board before expanding further.
- Avoid unnecessary database, framework or UI rewrites.
- Avoid expensive new data subscriptions.
- Avoid premature deep learning or reinforcement learning.
- Do not implement autonomous live trade execution.
- Retain advanced capabilities in the product backlog.

## 10. Acceptance criteria

Phase 6 MVP is complete when:

- All P0 corrective defects have regression tests and are resolved.
- All four P0 intelligence engines are operational.
- Individual and combined intelligence performance has been evaluated.
- Intelligence fusion is explainable.
- Wave Intelligence supports 5, 10, 21, 42 and 63 sessions.
- Daily ranked opportunities are visible in the platform.
- Swing, momentum and position trader candidates are supported.
- Each candidate has an explicit evidence classification.
- Risk, entry and invalidation information is available.
- Prospective paper testing is operational.
- Historical simulations and genuine forward results are clearly distinguished.
- All relevant existing and new tests pass.
- Known data limitations and remaining deficiencies are documented.

## 11. Delivery and reporting

Publish the completed implementation to GitHub.

Provide separate Phase 5.1 and Phase 6 implementation reports containing:

1. Features completed.
2. Defects corrected.
3. Architecture and integration changes.
4. Tests added and executed.
5. Historical research results.
6. Baseline comparisons.
7. Results by intelligence engine.
8. Results for intelligence combinations.
9. Results by market regime and holding horizon.
10. Wave Intelligence improvements.
11. Trading opportunity examples from actual platform outputs.
12. Forward-testing coverage and status.
13. Remaining limitations.
14. Recommended next research hypotheses.
15. Pending items in the backlog.

Be transparent about negative and inconclusive findings.

Do not change research definitions or acceptance criteria after seeing results without documenting the change.

The ultimate objective is to build a platform that gets progressively better at discovering real trading opportunities, not merely a platform containing an impressive collection of unvalidated strategies.

Proceed with Phase 5.1, validate the corrections, and then implement Phase 6 MVP.

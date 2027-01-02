# Phase 6.1 and Phase 7 — Trade Management Intelligence MVP

Act as a senior quantitative researcher, professional trading systems architect, portfolio manager, risk specialist and software engineer.

Review the current implementation of the Agentic Trading Platform and the Phase 5.1 and Phase 6 research reports.

Our objective is to evolve the platform into an intelligent system capable of consistently discovering, evaluating and managing potentially profitable trading opportunities.

We have now built sufficient opportunity discovery infrastructure. The next priority is to determine whether better entry, exit, timing, trade management and risk management can improve the economic outcomes of the opportunities discovered.

Do not undertake another major infrastructure redesign. Reuse existing capabilities wherever possible.

# 1. Phase 6.1 — Mandatory corrections

An independent audit identified the following issues in the latest implementation.

## 1.1 Earnings calendar look-ahead bias

The historical board research in `scripts/run_phase6.py` derives upcoming earnings dates from future actual reporting events.

This can introduce look-ahead bias because a future actual reporting date may not have been known at the historical decision time.

Requirements:

- Use point-in-time earnings calendar information where available.
- Distinguish scheduled dates known at the time from subsequently observed reporting dates.
- If historical scheduled dates are unavailable, remove the future-dependent exclusion from the primary historical test.
- Explicitly identify missing data.
- Recalculate affected board evidence.

## 1.2 Benchmark accounting

The forward-testing engine freezes relative returns before all relevant securities in an evaluation cohort have settled.

Requirements:

- Store absolute realized returns independently.
- Calculate benchmark-relative returns using a consistent eligible universe.
- Handle unresolved securities and delayed settlements correctly.
- Version benchmark corrections without overwriting original records.
- Do not treat partially settled cohorts as fully evaluated.

## 1.3 Halted and unresolved positions

The trade management engine can treat a position as closed at its last known price when trading has not resumed.

Requirements:

- Never assume a terminal execution price without supporting evidence.
- Distinguish confirmed delisting, suspension, missing data, trading halt and unresolved outcomes.
- Record actual executable exit dates and prices.
- Calculate holding periods and costs through the actual exit date.
- Preserve unresolved status until the outcome is established.

## 1.4 Portfolio exposure constraints

Net exposure is not consistently enforced at fill time.

In an independently reproduced scenario, the configured 30% net exposure limit was exceeded and reached 66%.

Requirements:

- Enforce applicable exposure constraints at both decision and execution time.
- Test asymmetric price gaps, partial fills, transaction costs and unavailable liquidity.
- Include gross exposure, net exposure, single-security concentration, sector concentration and available capital.
- Explicitly report exposure breaches caused by market movements in already-held positions.
- Define appropriate risk-reduction behavior without assuming that positions can always be liquidated.

## 1.5 Strategy validation consistency

Historical performance using one entry and exit methodology must not validate prospective results generated using a different methodology.

Requirements:

- Create a unique version identifier for each strategy and trade-management variant.
- Bind historical evidence to the exact entry, exit, sizing and execution rules tested.
- Bind forward-testing outcomes to the same variant.
- Track fixed-horizon returns separately from actual managed-trade returns.
- Record net realized paper-trading P&L, including applicable costs.
- Do not promote a strategy based on mismatched evidence.

## 1.6 Opportunity board consistency

- Distinguish unique securities from multiple opportunity records for the same security.
- Identify new, continuing, strengthening, weakening and expired opportunities.
- Track the actual candidates presented to users.
- Extend missed-wave analysis to all supported horizons, particularly 21, 42 and 63 sessions.
- Verify consistency between historical candidate qualification and nightly production qualification.

Add regression tests for each critical defect and quantify changes to previously reported research results.

Complete these corrections before promoting any additional trading strategies.

# 2. Phase 7 — Trade Management Intelligence

Build a modular trade-management layer that works with the existing opportunity board, Wave Intelligence, quantitative strategies and intelligence fusion engine.

The layer must evaluate:

1. Whether to enter an identified opportunity.
2. When to enter.
3. At what price to enter.
4. What invalidates the trading thesis.
5. How much risk the opportunity presents.
6. How long to hold.
7. When to exit.
8. Whether changing conditions require modifying the trade plan.

## 2.1 Entry Intelligence

Implement and compare a limited set of economically meaningful entry methodologies.

| Entry methodology | Logic |
|---|---|
| Immediate entry | Enter at the next executable session after identification |
| Breakout confirmation | Enter after price confirms movement beyond a predefined resistance level |
| Breakout and retest | Enter after a breakout successfully retests its breakout level |
| Pullback entry | Enter following a controlled retracement within a supportive trend |
| Consolidation entry | Enter following a consolidation and renewed directional movement |
| Delayed confirmation | Wait one to three sessions for evidence that the original opportunity remains valid |
| Price-sensitive entry | Enter only within a predefined acceptable price zone |
| No entry | Abstain when required confirmation or acceptable pricing never occurs |

For every entry methodology:

- Use only information available at the decision time.
- Define order validity and expiration.
- Model realistic execution and transaction costs.
- Track opportunities missed while waiting.
- Track false breakouts avoided.
- Measure opportunity cost.
- Compare against the same original opportunity cohort.

Do not simply compare the profitable subset of successfully filled orders against every immediate entry.

## 2.2 Entry Readiness and Price Extension Intelligence

Evaluate whether an opportunity is:

- Forming.
- Approaching an entry.
- Ready for entry.
- Waiting for confirmation.
- Too extended.
- Deteriorating.
- Expired.
- Invalidated.

Use relevant features such as:

- Distance from moving averages.
- Distance from breakout or support levels.
- ATR and volatility.
- Recent return acceleration.
- Volume characteristics.
- Relative strength.
- Wave lifecycle state.
- Market and sector conditions.

The platform must distinguish an attractive stock from an attractive entry at the current price.

## 2.3 Stop-Loss and Invalidation Intelligence

Existing research indicates that the current stop methodology reduces returns for many longer-horizon bullish opportunities.

Investigate this rather than assuming all stop losses improve outcomes.

Compare a small preregistered set of alternatives:

| Methodology | Logic |
|---|---|
| Existing volatility-based stop | Current implementation, used as baseline |
| Wider volatility-based stop | Allow additional normal price fluctuations |
| Technical invalidation | Relevant support, breakout or trend level fails |
| Trailing stop | Risk threshold adjusts following favorable movement |
| Thesis-based invalidation | Original supporting intelligence materially deteriorates |
| Time-based exit without price stop | Research benchmark for measuring the effect of stops |

For each methodology, measure:

- Net expectancy.
- Drawdown.
- Stop-out frequency.
- Subsequent recovery after stop-out.
- Maximum adverse excursion.
- Tail losses.
- Gap risk.
- Portfolio-level risk contribution.

Do not interpret the research benchmark without a price stop as authorization for unmanaged live risk.

## 2.4 Exit Intelligence

Compare:

- Fixed-horizon exits.
- Predefined profit targets.
- Trailing profit protection.
- Momentum deterioration.
- Relative strength deterioration.
- Trend breakdown.
- Wave exhaustion.
- Catalyst deterioration.
- Partial profit-taking.
- Thesis invalidation.

Measure whether each exit methodology improves actual net economic outcomes rather than simply increasing win rates.

Distinguish early profitable exits, premature exits, avoided losses and opportunities where additional returns were available.

## 2.5 Target and Risk-Reward Intelligence

Generate evidence-based potential movement ranges using:

- Comparable historical opportunities.
- Historical maximum favorable excursion.
- Historical maximum adverse excursion.
- Volatility.
- Trend strength.
- Wave lifecycle stage.
- Support and resistance.
- Holding horizon.
- Market and sector conditions.

Where data supports it, estimate:

- Probability of reaching different return thresholds.
- Probability of reaching a target before an invalidation level.
- Expected holding duration.
- Expected adverse movement.
- Net expected return after estimated costs.

Do not present uncalibrated probabilities or arbitrary target prices as reliable predictions.

## 2.6 Opportunity Decay and Trade Monitoring

Continuously reassess previously identified opportunities.

Track changes in:

- Directional evidence.
- Relative strength.
- Momentum.
- Wave stage.
- Catalyst relevance.
- Volume and volatility.
- Market conditions.
- Sector leadership.
- Risk-reward characteristics.

Make it possible to distinguish whether an opportunity is strengthening, unchanged, weakening, exhausted or invalidated.

Preserve the original recommendation, evidence and model version. Do not retrospectively change the historical trading thesis.

## 2.7 Position Sizing MVP

Implement and compare:

- Equal-dollar allocation.
- Fixed-risk allocation.
- Volatility-adjusted allocation.
- Portfolio-risk-constrained allocation.

Account for:

- Available capital.
- Distance to invalidation.
- Volatility and gap risk.
- Liquidity.
- Security concentration.
- Sector concentration.
- Correlated positions.
- Existing portfolio exposure.

Do not build a full institutional portfolio optimizer in this release. That belongs in Phase 9.

# 3. Priority research experiments

Focus research on the following hypotheses.

## Hypothesis A — Long-only medium-term momentum

Phase 5.1 reported that the 63-session long-only momentum portfolio generated annualized returns of approximately 25.2% and 16.4% in the two historical periods, compared with 15.7% and 13.6% for the S&P 500.

However, it experienced approximately 40% maximum drawdown, and the historical periods are not independent validation.

Investigate:

- 21, 42 and 63-session holding periods.
- Entry and exit alternatives.
- Concentration and volatility controls.
- Relative strength confirmation.
- Market regime sensitivity.
- Sector sensitivity.
- Market beta and factor exposure.
- Risk-adjusted performance.
- Exposure-matched benchmarks.

Determine whether the reported advantage reflects genuine stock selection, market exposure or other systematic factors.

Do not require a profitable short strategy for a long-only strategy to qualify for further research.

## Hypothesis B — Catalyst repricing

Investigate whether catalyst-driven opportunities improve when combined with:

- Positive or negative earnings surprises.
- Guidance changes where timestamped data is available.
- Post-announcement relative strength.
- Volume confirmation.
- Sector strength.
- Subsequent price consolidation.
- Persistence of the initial price reaction.

Determine which catalyst-driven movements persist and which reverse.

## Hypothesis C — Genuine versus false breakouts

Phase 6 found that false breakouts sometimes displayed stronger volume and intelligence scores than successful breakouts.

Investigate:

- Immediate breakout entry.
- One-to-three-session confirmation.
- Successful retest.
- Consolidation after initial expansion.
- Relative strength persistence.
- Volume normalization.
- Failed breakout recovery.

Determine whether waiting improves net expectancy after accounting for missed opportunities.

## Hypothesis D — Wave trade management

Evaluate Wave Intelligence separately at 5, 10, 21, 42 and 63-session horizons.

Prioritize medium-term 21 and 42-session waves.

Determine:

- Which lifecycle stages offer the best executable opportunities.
- Whether earlier identification produces better economic outcomes.
- Which entry methodologies capture the most remaining wave potential.
- Which exit methodologies capture sustained moves.
- Which stops remove potentially successful opportunities prematurely.
- Which wave candidates never develop sufficiently to justify an entry.

Include matched unsuccessful waves and false formations, not only successful historical examples.

## Hypothesis E — Conditional intelligence

Investigate whether the existing intelligence engines contribute incremental value to particular opportunity categories or market conditions rather than requiring universal usefulness.

For example:

- Compression may help estimate movement magnitude without predicting direction.
- Catalyst repricing may be more useful for certain event-driven opportunities.
- Relative strength may be useful for continuation rather than reversal.
- Sector leadership may have different implications at short and medium horizons.

Test complementary combinations using predefined hypotheses and ablation studies.

Do not introduce indiscriminate weighted scores.

# 4. Trade Management Lab

Build or enhance a dedicated Trade Management Lab within the existing platform.

The lab should allow comparisons of different entry and exit methodologies applied to the same opportunity population.

Support analysis by:

- Strategy.
- Opportunity category.
- Trader persona.
- Holding horizon.
- Long or short direction.
- Entry methodology.
- Exit methodology.
- Stop methodology.
- Market regime.
- Sector.
- Volatility.
- Liquidity.
- Wave lifecycle stage.

Display:

- Number of opportunities.
- Number of executable trades.
- Fill rate.
- Expired and unresolved opportunities.
- Net expectancy.
- Win rate.
- Average winner and loser.
- Profit factor.
- Maximum drawdown.
- Annualized portfolio return.
- Sharpe and Sortino ratios where meaningful.
- Transaction costs.
- Benchmark-relative performance.
- Statistical uncertainty.

Show baseline results alongside each enhanced methodology.

# 5. Enhance the Trading Opportunity Board

Integrate trade-management outputs into the existing board.

Each opportunity should include:

- Original opportunity thesis.
- Supporting and contradictory intelligence.
- Evidence classification.
- Expected holding horizon.
- Wave lifecycle stage.
- Entry readiness.
- Proposed entry methodology.
- Indicative entry price range.
- Entry trigger.
- Order expiration.
- Invalidation conditions.
- Indicative target range.
- Risk-reward characteristics.
- Position-sizing assumptions.
- Historical evidence and uncertainty.
- Paper-trading status.
- Current opportunity status.
- Reason for any status change.

Clearly distinguish indicative signal-time prices from actual executable fill prices.

A stock should not appear as a new independent opportunity every day merely because the same thesis remains active.

Create a persistent opportunity identifier and manage its lifecycle.

# 6. Prospective paper-trading engine

Establish a consistent lifecycle for paper-trading opportunities:

1. Opportunity identified.
2. Trade plan created.
3. Entry pending.
4. Entry triggered.
5. Position opened.
6. Position monitored.
7. Trade plan modified according to predefined rules.
8. Position partially or fully closed.
9. Performance recorded.
10. Outcome attributed and analyzed.

Preserve immutable records of:

- Signal timestamp.
- Available information.
- Strategy version.
- Trade-management variant.
- Order instructions.
- Simulated fills.
- Price, quantity and costs.
- Subsequent trade-management decisions.
- Realized and unrealized P&L.
- Closure or invalidation reason.

Track alternative execution methodologies as separate shadow variants without double-counting portfolio capital.

Do not implement autonomous live trading.

# 7. Research methodology and guardrails

The purpose is to improve trading outcomes honestly, not to manipulate tests until profitable strategies emerge.

Maintain the following requirements:

- Point-in-time data.
- No look-ahead bias.
- No survivorship bias.
- Realistic execution assumptions.
- Explicit transaction costs.
- Correct treatment of missing and unresolved outcomes.
- Appropriate benchmark comparisons.
- Risk and capital constraints.
- Preregistered research hypotheses.
- Appropriate multiple-testing corrections.
- Walk-forward evaluation.
- Independent prospective testing.
- Explicit strategy versioning.

The historical periods already examined in earlier phases must not be described as untouched validation.

Do not require every strategy to beat the S&P 500 as its sole success criterion.

Evaluate separately:

1. Absolute profitability.
2. Risk-adjusted profitability.
3. Benchmark-relative profitability.
4. Predictive and ranking quality.
5. Trading executability.
6. Portfolio contribution.

Evaluate long-only and short strategies independently.

Use a limited, meaningful set of trade-management variants rather than unrestricted parameter optimization.

Do not promote strategies merely because they have attractive historical returns.

# 8. Phase 7 MVP acceptance criteria

The release is complete when:

- All critical Phase 6.1 corrections are implemented and regression-tested.
- Entry Intelligence is operational.
- Entry readiness and opportunity decay are operational.
- Alternative stop and exit methodologies are researched.
- Position-sizing MVP is available.
- The Trade Management Lab compares methodologies against common baselines.
- The opportunity board includes complete evidence-qualified trade plans.
- Opportunities have persistent identifiers and lifecycle tracking.
- Prospective paper-trade records match the exact methodology being evaluated.
- Research hypotheses A through E are evaluated.
- Historical and prospective results are clearly separated.
- Existing and new tests pass.
- Remaining limitations and inconclusive findings are documented.

A profitable backtest is not a mandatory software acceptance criterion. Honest evaluation, correctly implemented functionality and meaningful research are mandatory.

# 9. Scope limitations

Keep Phase 7 focused.

Do not implement:

- Additional large-scale intelligence engines.
- Full institutional portfolio optimization.
- Advanced deep learning.
- Reinforcement learning.
- New expensive data subscriptions.
- Intraday or scalping infrastructure.
- Options and order-flow infrastructure.
- Autonomous live trading.
- Multi-asset expansion.

Retain these capabilities in the backlog for their designated phases.

# 10. Delivery requirements

Publish the completed implementation to GitHub.

Provide separate Phase 6.1 and Phase 7 reports containing:

1. Corrections and regression tests.
2. Feature delivery status.
3. Architecture and integration changes.
4. Research hypotheses and predefined methodologies.
5. Baseline and enhanced performance comparisons.
6. Results by trading persona and holding horizon.
7. Entry and exit methodology results.
8. Stop-loss and invalidation methodology results.
9. Position sizing results.
10. Wave trade-management results.
11. Momentum and catalyst research results.
12. Examples from the actual opportunity board.
13. Prospective paper-testing coverage.
14. Known limitations.
15. Proposed follow-up hypotheses and backlog items.

Be transparent about negative and inconclusive results.

Document any changes made to research definitions after seeing results.

Our ultimate objective is not simply to build more features. It is to determine which opportunities are worth pursuing, under which conditions, using which trading methodologies, with what independently established evidence.

Proceed with Phase 6.1 and then implement Phase 7 MVP.

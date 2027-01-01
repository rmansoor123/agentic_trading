# The user's instruction of 2027-01-01: Phase 4.1, then Phase 5 MVP (word for word)

Implement Phase 4.1 followed by Phase 5 MVP, subject to passing the Phase 4.1 acceptance gate.

**Primary objective**

Identify and evaluate economically meaningful trading opportunities using statistically sound research, reliable execution simulation and quantitative predictive models. Prioritize measurable lead quality and net portfolio performance over feature count.

## Part A — Phase 4.1 remediation

1. Fix the unconditional strategy grading defect in matrix.py. Separate absolute profitability, benchmark outperformance, risk-adjusted performance and statistical confidence.
2. Correct fill-time cash, leverage, margin and gross-exposure enforcement in the portfolio simulator. Account for opening gaps, partial fills, transaction costs and whole-share constraints.
3. Remove future-data leakage associated with final price records, delistings and missing prices.
4. Ensure unresolved trading halts do not release capital prematurely. Use verified settlement or executable exit information.
5. Correct forward journal maturity accounting. Preserve original trade outcomes while allowing evaluation eligibility to change when the cohort matures.
6. Correct incomplete and uncertain wave outcome labels.
7. Evaluate opportunity rankings using the candidate population available at each actual decision time.
8. Reconcile historical and forward execution and cost assumptions. Track borrow availability and cost uncertainty.
9. Add synthetic positive-edge, negative-edge and random-control strategies to test the research engine.
10. Rerun affected historical studies and provide a before-and-after comparison.

Do not change research thresholds merely to obtain profitable results.

## Part B — Quantitative Alpha Discovery

1. Build a quantitative research layer using the existing point-in-time opportunity database.
2. Start with five strategy families: cross-sectional momentum, residual momentum, short-term reversal, earnings drift and sector leadership rotation.
3. Evaluate individual factors, factor combinations, factor stability, redundancy and incremental predictive value.
4. Implement transparent ranking, logistic regression and regularized return-prediction baselines. Introduce more complex models only when simpler baselines justify the experiment.
5. Predict forward absolute return, benchmark-relative return, directional outcome, movement potential and downside separately.
6. Research multiple holding horizons, particularly 5, 10, 21, 42 and 63 trading sessions.
7. Evaluate performance by market regime, sector, liquidity, volatility, catalyst and trader persona.
8. Measure information coefficient, rank correlation, top-K precision, calibration, net expectancy, turnover and risk-adjusted portfolio returns.
9. Investigate how much predictive information survives realistic execution delays, transaction costs and capital constraints.
10. Use time-aware validation, purging of overlapping outcomes, registered hypotheses and frozen forward evaluation. Do not treat previously examined historical periods as independent validation.

## Part C — Wave Intelligence 3.0

1. Prioritize early-wave precision, directional prediction and false-positive reduction.
2. Build separate discovery, qualification, ranking and entry-readiness stages.
3. Compare genuine waves against failed formations and matched non-wave stocks.
4. Investigate factor characteristics before successful bullish and bearish waves.
5. Measure precision-recall trade-offs at different lead-list sizes.
6. Evaluate detection lead time, captured move magnitude, missed opportunities, maximum adverse excursion and entry-before-invalidation outcomes.
7. Compare the advanced wave ranker against simple momentum, breakout and relative-strength baselines.
8. Integrate findings into the existing Leads and Labs pages.

## Part D — Forward economic evaluation

1. Continue daily shadow and paper evaluation using frozen inputs and model versions.
2. Maintain separate cohorts for each strategy, model, horizon and persona.
3. Compare advanced ranked leads against simple baseline strategies and the full candidate population.
4. Implement portfolio-level net return, equity curve, drawdown, turnover and exposure comparisons.
5. Record failed triggers, unfilled orders, unresolved outcomes and rejected candidates.
6. Allow the system to abstain when evidence is insufficient.

## Mandatory deliverables

- Phase 4.1 remediation report and regression tests.
- Before-and-after historical results.
- Quantitative research and factor-performance reports.
- Baseline predictive models and their validation results.
- Wave Intelligence precision-recall evaluation.
- Updated Leads and Labs workflow.
- Capital-constrained portfolio simulations.
- Forward paper-trading journal.
- Documented remaining limitations and deferred enhancements.

## Scope restrictions

Reuse existing data and infrastructure. Prioritize daily-equity research and swing, momentum and position trading horizons. Do not purchase additional data or enable live automated execution.

Keep Phase 5 narrow. Do not build every quantitative strategy or machine-learning model in this iteration. Do not search indefinitely until profitable historical results appear.

Return the completed MVP for independent audit.

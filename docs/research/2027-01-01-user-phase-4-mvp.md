# Phase 4 MVP, the user's instruction (2027-01-01, word for word)

Implement Phase 4 MVP: Economic Edge Discovery, Wave Intelligence 2.0, Conditional Strategy Intelligence and Portfolio Intelligence.

**Primary objective.** The platform must evolve from generating analytical signals to identifying, ranking and evaluating potentially profitable trading opportunities. Do not prioritize adding features solely for architectural completeness.

**1. Complete Phase 3 remediation**
- Fix unresolved trading halts and uncertain historical price paths in forward evaluation.
- Handle missing scores and empty candidate populations correctly.
- Freeze all lead inputs, strategy versions, data versions, execution assumptions and trade plans.
- Reconcile historical simulation and forward paper evaluation.
- Distinguish pending, unfilled, unresolved, rejected and completed trades.

**2. Enhance Wave Intelligence**
- Implement research for early wave formation, ignition, acceleration, continuation, resumption, exhaustion and failure.
- Separate movement potential, direction, magnitude, duration, entry timing and downside risk.
- Evaluate multiple horizons, including 5, 10, 21, 42, 63, 126 and eventually 252 trading sessions.
- Define unusually large moves using both absolute returns and volatility-adjusted, benchmark-relative returns.
- Measure detection lead time, how much of the subsequent move was captured, false positives, missed waves and adverse excursions.
- Compare historical winners with failed formations, negative movers and matched controls.
- Research historical analogues and catalyst-conditioned waves.
- Do not equate volatility with directional predictability.

**3. Implement conditional strategy intelligence**
- Evaluate existing strategies across market regimes, sector conditions, liquidity groups, volatility groups, catalysts and stock characteristics.
- Measure whether combinations of intelligence improve performance beyond simple baselines.
- Identify redundant, complementary and conflicting signals.
- Report absolute net profitability separately from benchmark outperformance.
- Distinguish negative expectancy, inconclusive evidence and statistically supported positive expectancy.
- Do not discard an entire strategy family merely because one fixed rule implementation underperforms.
- Register hypotheses before testing. Avoid unrestricted parameter optimization, multiple-testing bias and reuse of historical validation as independent evidence.

**4. Research and optimize the Daily Book**
- Implement a capital-constrained portfolio replay with actual daily equity, cash, holdings, orders and turnover.
- Compare daily, weekly, biweekly and monthly rebalancing.
- Research position retention, staggered entries, replacement thresholds and turnover-aware ranking.
- Include realistic transaction costs, slippage, liquidity limits and borrow assumptions.
- Measure compounded net returns, Sharpe ratio, maximum portfolio drawdown, concentration and benchmark-relative returns.
- Stress-test costs and entry delays.
- Report whether the underlying gross signal survives actual net portfolio simulation.

**5. Improve Labs and Leads**
- Integrate the enhanced wave, conditional-strategy and portfolio intelligence into existing interfaces.
- Provide separate movement potential, directional evidence, entry readiness and risk assessments.
- Show the wave lifecycle stage, trader persona, horizon, trigger, invalidation, historical comparable setups and uncertainty.
- Rank leads against transparent baseline methods.
- Retain all candidates and rejection reasons, including days with no opportunities.
- Continue forward paper-trading evaluation without hindsight.
- Evaluate ranking quality, lead precision, net expectancy and incremental contribution of each intelligence component.

**6. Mandatory deliverables.** Working enhanced Leads and Labs workflow. Wave Intelligence 2.0 research report. Conditional strategy performance matrix. Daily Book turnover and portfolio simulation report. Actual net portfolio equity curves with benchmark comparisons. Forward paper-trading journal. Regression and integration test results. Documented limitations and deferred enhancements.

**Scope restrictions.** Use existing data and infrastructure wherever possible. Prioritize daily-equity trading research. Do not purchase additional data, enable live automated execution or build complex machine-learning infrastructure in this MVP.
Preserve independent forward evaluation and do not optimize until profitable results appear. If no reliable edge is discovered, report that honestly and explain the next economic hypothesis worth investigating.
Stop at MVP completion and return the implementation for independent audit.

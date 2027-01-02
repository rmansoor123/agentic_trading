# Phase 8.1 + Phase 9 MVP — Portfolio Intelligence, Risk Management and Economic Edge Discovery

Act as a senior quantitative researcher, hedge fund portfolio manager, trading systems architect and software engineer.

Our primary objective is to build a platform capable of consistently identifying attractive trading opportunities and eventually demonstrating positive, risk-adjusted economic returns after realistic costs.

Do not assume that adding more indicators, filters or strategies improves profitability. Focus on extracting incremental value from our existing capabilities.

## Part 1 — Phase 8.1 mandatory corrections

The independent code audit of commit `622d69b8c932caf7d215841614f1c59c8b43525e` identified the following issues.

### 1.1 Paper portfolio integrity and crash recovery

**Priority: P0**

The ledger can read uncommitted parquet files after an interrupted write. A synthetic test reproduced a scenario where restarting the account incorrectly increased its equity from $200,000 to $400,000.

Requirements:

- Treat committed ledger records and their manifest as the authoritative source.
- Ensure atomic writes, recovery and idempotent processing.
- Detect incomplete, duplicate, orphaned or corrupted records.
- Reconcile cash, positions, realized P&L and unrealized P&L.
- Never count the same cash contribution, fill or settlement twice.
- Ensure the integrity checker identifies incomplete or inconsistent account history.
- Review equivalent recovery issues in the opportunity-level paper-trading journal.
- Preserve all valid previously written forward records.

Test interruptions at every critical write stage, followed by repeated restarts.

### 1.2 Wave outcome integrity

**Priority: P0**

The historical wave evaluation can incorrectly classify a stock as having completed an unsuccessful wave when it stopped trading after entry and no subsequent valid prices exist.

Review `run_phase8_ideas.touch()` and related outcome calculations.

Distinguish between:

- Successful wave.
- Unsuccessful wave.
- Stop reached.
- Target reached.
- Halted security.
- Unresolved outcome.
- Untrustworthy price.
- Missing observations.
- Expired opportunity.
- Opportunity that could not be entered.

Ensure incomplete or untrustworthy price paths do not become completed negative labels.

Handle opening gaps and ambiguous intraday target/stop ordering consistently with our execution assumptions.

Rerun affected wave research and quantify changes in precision, recall, return calculations and sample coverage.

### 1.3 Opportunity ranking consistency

**Priority: P1**

The independent audit reproduced a case where a rank-2 opportunity was displayed while the rank-1 opportunity was omitted.

Review `alpha/rank.py`, board selection and portfolio candidate selection.

Ensure:

- Deterministic ranking.
- Correct top-K selection.
- Consistent evidence classification.
- Correct separation by strategy, direction and horizon.
- Explicit rules for duplicate opportunities.
- Consistency between displayed rankings and actual candidate selection.
- Clear disclosure whenever portfolio selection differs from opportunity ranking.

Freeze actual selected candidate IDs and their rankings in forward records.

Do not retrospectively modify existing orders.

### 1.4 Strategy validation and version integrity

Strategy promotion must depend on genuine prospective evidence, not reconstructed performance using retrospectively revised prices.

Connect every strategy evaluation to its exact:

- Strategy version.
- Feature and model version.
- Prediction horizon.
- Ranking version.
- Execution rules.
- Position-sizing rules.
- Transaction cost assumptions.
- Benchmark.
- Data version.

Ensure immutable prospective records and historical simulations are reported separately.

Keep automatic strategy promotion disabled until these requirements are satisfied.

### 1.5 Research reproducibility

Investigate the unexplained inconsistent historical study runs reported in Phase 8.

Record input hashes, data versions, software versions and experiment configurations.

Use deterministic execution wherever possible. Treat matching repeated research runs as evidence of reproducibility, not proof that the underlying methodology is correct.

If the root cause cannot be resolved within the MVP, isolate the affected research and clearly document the remaining limitation.

---

# Part 2 — Phase 9: Portfolio Intelligence

## 2.1 Build on the existing portfolio infrastructure

Review and reuse the existing portfolio constructors, account simulator, risk modules and forward paper-trading ledger.

Do not create another independent portfolio engine unless there is a demonstrated architectural requirement.

The portfolio intelligence layer should answer:

1. Which opportunities deserve capital?
2. How much capital should each opportunity receive?
3. Which opportunities duplicate existing exposures?
4. What is the resulting portfolio risk?
5. What is the expected economic contribution?
6. How is realized performance attributable to individual strategies?

Support independent research portfolios and a combined portfolio without double-counting capital.

## 2.2 Position sizing

Evaluate a small number of economically motivated sizing methods:

- Equal-weight allocation.
- Stock-volatility-adjusted allocation.
- Risk-per-trade allocation.
- Portfolio-volatility-adjusted allocation.
- Risk-constrained allocation.

Reuse existing sizing methods where available.

For portfolio-volatility adjustment, preregister one simple method using only lagged portfolio information. Do not optimize the volatility target or lookback to maximize historical returns.

Report the resulting exposure, turnover, returns and drawdowns.

Include explicit handling of:

- Minimum trade size.
- Cash availability.
- Transaction costs.
- Liquidity and trading capacity.
- Single-stock concentration.
- Sector concentration.
- Gross and net exposure.
- Correlated positions.

## 2.3 Portfolio risk intelligence

Build or enhance portfolio-level visibility into:

- Realized and estimated volatility.
- Maximum drawdown.
- Market beta.
- Sector and industry exposures.
- Correlation and concentration.
- Factor exposures where reliable data exists.
- Long and short exposure.
- Cash exposure.
- Liquidity risk.
- Gap risk.
- Unresolved and stale positions.

Create stress tests using historical market sell-offs and clearly defined hypothetical scenarios.

Do not rely exclusively on stop-loss orders to control portfolio risk.

---

# Part 3 — Priority quantitative research

## Track A — Momentum portfolio improvement

Our most promising existing research candidate is the 63-session, 50-stock momentum portfolio.

Reported historical annualized results:

- 2017–2020: +24.5%.
- 2021–2026: +16.9%.
- Exposure-matched SPY: +14.8% and +13.1%.
- Maximum drawdown reached approximately 44% in the later period.

These results are promising but do not establish statistically reliable risk-adjusted alpha.

Preserve this exact baseline.

Investigate whether portfolio-level risk management can improve its economic characteristics without destroying its return potential.

Compare:

| Variant | Description |
|---|---|
| Baseline | Existing 50-stock, 63-session momentum portfolio |
| Volatility-adjusted | Same opportunities with volatility-based portfolio exposure |
| Risk-constrained | Same opportunities with explicit portfolio risk constraints |
| Random control | Randomly selected, comparable stocks |
| SPY | Buy-and-hold total-return benchmark |
| Exposure-matched SPY | Benchmark with comparable market exposure |

Limit the number of variants. Avoid another large parameter search.

Evaluate:

- Annualized net returns.
- Maximum drawdown.
- Sharpe and Sortino ratios.
- Market beta.
- Tracking error and information ratio.
- Benchmark-relative return.
- Turnover and transaction costs.
- Percentage of profitable periods.
- Recovery periods after drawdowns.
- Factor-adjusted performance where feasible.

Distinguish reduced drawdown achieved through better portfolio construction from reduced drawdown achieved merely through holding more cash.

## Track B — Wave-enhanced trading intelligence

Do not assume wave intelligence must independently generate directional trades to be valuable.

The existing research indicates that movement magnitude is more predictable than direction.

Investigate whether wave intelligence can improve:

- Momentum trade selection.
- Potential target distance.
- Holding-period selection.
- Position sizing.
- Timing of trade entry.
- Early identification of unusually large movements.

Compare:

1. Existing momentum strategy.
2. Momentum with a simple historical volatility baseline.
3. Momentum with wave magnitude information.
4. Momentum with wave magnitude used for target or holding-period selection.

Keep each hypothesis separate.

Use the previously defined horizons of 5, 10, 21, 42 and 63 sessions, emphasizing 21, 42 and 63.

Measure whether wave information adds value beyond existing momentum and volatility information.

Continue researching early detection, false formations, direction and missed waves, but do not initiate another unrestricted feature or parameter search.

Where appropriate, support the new wave forecasts as explicitly labeled, versioned research or shadow predictions on the existing opportunity board.

Do not present unvalidated forecasts as established probabilities.

## Track C — Preliminary long/short portfolio intelligence

Standalone short strategies have performed poorly in our historical research.

Do not assume that shorting the weakest stocks is sufficient to create short-side alpha.

Conduct a limited research experiment comparing:

- Long-only momentum.
- Long momentum with an index hedge.
- Long momentum with a small industry-matched short hedge.
- Existing long/short portfolio baseline.

For industry-matched hedges, investigate whether selecting a relatively weaker but comparable company improves portfolio-level risk-adjusted returns.

Account for:

- Sector and beta exposure.
- Hedge ratios.
- Both legs' execution costs.
- Borrowing costs and availability assumptions.
- Short squeezes and recalls.
- Gap risk.
- Joint entry and exit.
- Incremental contribution of the short position.

Allow the system to abstain from selecting a short when the evidence or feasibility requirements are insufficient.

This is a preliminary portfolio hedging experiment, not a full statistical arbitrage or pairs-trading implementation.

---

# Part 4 — Performance attribution and economic edge

This is an important capability for the platform.

For each strategy and portfolio, explain where returns and losses came from.

Separate, where measurable:

1. Broad market exposure.
2. Industry and sector exposure.
3. Momentum exposure.
4. Other material factor exposures.
5. Stock-specific residual returns.
6. Trade selection.
7. Entry and exit management.
8. Position sizing.
9. Hedging.
10. Trading costs and borrowing costs.

Support comparisons between:

- Individual opportunity performance.
- Strategy performance.
- Combined portfolio performance.
- Benchmark performance.
- Risk-adjusted performance.

A strategy generating positive absolute returns is not necessarily generating alpha.

Conversely, a strategy that does not outperform SPY may still have value in reducing portfolio risk or diversifying other strategies.

Evaluate both dimensions.

---

# Part 5 — Opportunity and portfolio integration

Continue using the existing opportunity board and research interfaces.

For each displayed opportunity, make available where supported:

- Strategy and originating intelligence engines.
- Direction and intended horizon.
- Evidence classification.
- Opportunity ranking and reason for ranking.
- Expected movement range, where sufficiently supported.
- Entry conditions.
- Invalidation conditions.
- Portfolio contribution.
- Relevant portfolio risk and exposure constraints.
- Research or forward-testing status.

Distinguish:

- An attractive-looking individual setup.
- A setup supported by historical evidence.
- An executable paper-trading opportunity.
- An opportunity suitable for a particular portfolio.
- A prospectively validated opportunity.

A stock can be attractive individually but unsuitable for a particular portfolio because of concentration or correlated exposure.

Do not force the platform to generate trades.

---

# Part 6 — Forward validation

Continue the existing prospective paper-trading accounts after accounting integrity has been established.

Preserve valid historical forward records and first orders.

For new research variants:

- Freeze the strategy before prospective evaluation.
- Maintain separate shadow accounts or immutable shadow opportunity records.
- Record actual candidate eligibility and selection.
- Use realistic entry, exit, costs and portfolio constraints.
- Track skipped and unfilled opportunities.
- Maintain full portfolio continuity.
- Do not discard losing or unresolved observations.
- Do not promote strategies prematurely.

Both previously studied historical periods have already been examined repeatedly. Treat them as historical development evidence, not untouched confirmation datasets.

Report genuine forward evidence separately.

---

# Part 7 — Keep Phase 9 an MVP

Do not implement the following during this phase:

- Full statistical arbitrage and pairs-trading platform.
- Complex machine learning architectures.
- Additional expensive data subscriptions without demonstrated need.
- Full options trading.
- Multi-asset execution.
- Live brokerage order execution.
- ETF issuance or commercialization.
- The proposed opportunistic SPY reallocation strategy.
- Major UI redesign.
- Conversational AI capabilities.

These remain future initiatives or parking-lot items.

Reuse the existing infrastructure and concentrate on economic value.

# Part 8 — Deliverables

Provide:

1. Phase 8.1 correction report with before/after results and regression tests.
2. Phase 9 implementation and architecture summary.
3. Preregistered hypotheses and experiment definitions.
4. Momentum portfolio comparison.
5. Wave incremental-value research report.
6. Preliminary long/short hedging comparison.
7. Portfolio risk and performance attribution report.
8. Example output showing actual opportunities generated by the platform, including their evidence classification.
9. Updated status of all affected forward paper-trading accounts.
10. Automated test results.
11. Known limitations and unresolved risks.
12. GitHub commit references and reproducible experiment commands.
13. Recommendations for Phase 10.

Report negative and inconclusive results honestly.

Successful completion means delivering trustworthy research, correct portfolio accounting and measurable opportunity-quality improvements. It does not require artificially manufacturing a profitable backtest.

Maintain the platform's existing functionality and preserve all research history.

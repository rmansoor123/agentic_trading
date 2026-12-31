# The user's review of Phase 1, 2026-12-30, word for word

## First message

1. What has been completed and what is left?
Phase 1 requirement    Status    My assessment
Historical survivorship bias    Partial    Delisted stocks added, but historical coverage remains incomplete.
Look-ahead bias    Partial    Improved earnings and filing dates, but estimated publication dates and historical data leakage remain concerns.
Corporate actions    Partial    Split handling improved; 121 incorrect splits remain, according to the agent's report.
Monthly trading observations    Passed    Previously skipped monthly trades now renew correctly in the new engine.
Gap-through-stop calculations    Partial    Ordinary stop gaps work, but some opening-gap scenarios fail.
Transaction costs    Partial    Spread, slippage and borrow costs are modeled, but remain assumptions.
Trading session alignment    Partial    Improved in the new engine; missing prices and older research engines still need attention.
Overlapping trades    Passed    New engine prevents overlapping positions in the same stock.
Capital constraints    Failed    I reproduced an account spending more cash than it has available.
Gross and net returns    Passed    Separated in the new engine.
Benchmark calculations    Partial    Trade and benchmark exit prices are not consistently time-aligned.
Profitable synthetic strategy    Passed    Engine detects a deliberately introduced positive edge.
Unprofitable synthetic strategy    Passed    Engine detects a deliberately introduced negative edge.
Regime-dependent strategy    Passed    Engine detects an edge that exists only under specific conditions.
False positive and negative testing    Partial    Good initial tests; more robust statistical validation needed.
Integration across entire platform    Partial    Several older backtesting components still have the previously identified defects.

## Second message

1. Fix the five simulation defects I independently reproduced
Defect    Actual test result    Required correction
Capital allocation    A fully invested account incurred fees and ended up with negative cash.    Reserve cash for fees and enforce buying-power constraints.
Opening gap through profit target    A stock opened at $125, above its $120 target, but the engine subsequently recorded an exit at its $90 stop.    Process opening executions before evaluating intraday price movements.
Missing trading data    The engine exited a halted or missing-price stock at its previous closing price.    Do not assume execution at a price at which the stock could not be traded.
Benchmark comparison    A trade exited at the open, but its benchmark was measured at the closing price.    Align benchmark entry and exit timing, or explicitly disclose an approximation.
End-of-data handling    An already completed stop-loss trade was excluded because the full intended holding period was unavailable.    Distinguish completed trades from unresolved trades and handle research censoring explicitly.
These are genuine defects reproduced by running the latest engine, not simply theoretical concerns.
2. Complete historical data integrity
The coding agent's own report acknowledges the following unresolved issues:
Remaining problem    Impact
1,440 delisted companies missing fundamental and industry information    Historical fundamental and sector strategy tests may be biased.
121 incorrect stock splits    May create artificial gains, losses or signals.
Incorrect treatment of certain liquidation distributions    Can produce false crashes.
Delisted stocks assigned estimated terminal losses    Actual delisting proceeds are not necessarily represented.
Historical insider, short-interest and news data incomplete for delisted stocks    Strategies using these inputs cannot be considered fully validated.
Estimated financial reporting dates    Financial statements may be treated as available before they were actually published.
Require your agent to produce a data-quality and coverage report by strategy and historical period. Where missing data cannot be recovered, it must restrict which strategies can be validated rather than claim that survivorship or look-ahead bias has been eliminated.
3. Unify the research and backtesting engines
This is an important architectural concern.

The coding agent introduced a new engine in src/barstore/lab/engine.py, but several older research components remain in the platform with previously identified defects.

Tell the agent to:
- Inventory every component that calculates trade returns or simulates trades.
- Establish one authoritative execution and accounting engine.
- Migrate or deprecate inconsistent legacy implementations.
- Ensure the Daily Book, Wave Intelligence, strategy testing and portfolio backtesting use consistent calculation standards.
- Add integration tests proving that the same trade produces the same result across the platform.
I don't want different screens reporting different profitability figures for identical trades.
4. Complete statistical validation
The agent has successfully demonstrated that the engine can identify synthetic profitable, unprofitable and regime-dependent strategies.

What remains is:
- Walk-forward and genuinely untouched validation periods.
- Statistical treatment of correlated and overlapping trades.
- Multiple-hypothesis testing corrections.
- Sensitivity to changes in costs and execution assumptions.
- Minimum detectable edge and statistical power for each strategy.
- Experiment tracking, including failed experiments.
- Confidence intervals around expected returns.
Do not classify an inconclusive strategy as unprofitable. Equally, do not classify a promising strategy as proven.

# The system to build, in 16 phases: notes from the user, 2026-12-30, word for word

1. The overall system you should build
Market Data & Intelligence
Price · Volume · Fundamentals · News · Options · Flow · Macro
Market Regime Engine
What environment are we in?

Sector & Industry Engine
Where is capital moving?

Stock Intelligence Engine
Which securities are interesting?

Catalyst Intelligence Engine
Why are they moving?


Strategy Applicability
Which strategies fit the conditions?

Wave Intelligence
Which emerging moves have potential?


Opportunity Discovery & Ranking
Probability · Expected return · Downside · Evidence · Tradability
Trade Management
Entry, exit, invalidation and holding period

Portfolio Risk
Position sizing, exposure and concentration


Ranked Trading Opportunities by Persona
Scalp · Day · Momentum · Swing · Wave · Position · Investment
Continuous Research, Validation & Feedback
Evaluate predictions, track outcomes, identify deterioration and improve models.


You already have parts of most of these engines. The objective should be to connect and improve them, not rebuild everything.
2. Overall implementation sequence
Phase    What to build    Priority
1    Research and backtesting integrity    P0
2    Historical opportunity and outcome database    P0
3    Market regime classification    P0
4    Sector, industry and capital rotation    P0
5    Stock intelligence and feature engineering    P0
6    Strategy family and applicability framework    P0
7    Conditional strategy research    P0
8    Opportunity ranking and prediction    P0
9    Dynamic entry and exit engine    P0
10    Portfolio and risk management    P0
11    Wave Intelligence Engine    P1
12    Persona-specific lead generation    P1
13    Independent validation and paper trading    P0 — before any strategy promotion
14    Continuous learning and performance monitoring    P1
15    Agentic AI research orchestration    P1
16    Advanced options, order flow and microstructure    P2
Here is exactly what I would tell your agent to do at each stage.
Phase 1 — Fix and validate the research engine
Tell your agent:
Before researching any additional strategies, independently validate the historical data, backtesting engine, trade simulator, statistical methodology and benchmark calculations. Demonstrate that the engine can correctly identify a deliberately constructed profitable strategy, an unprofitable strategy and a strategy that only works under specific market conditions.

Require the following:
- Eliminate look-ahead and survivorship bias.
- Correct corporate-action adjustments.
- Fix skipped monthly observations.
- Correct gap-through-stop calculations.
- Account for transaction costs, spread, slippage and borrow fees.
- Calculate returns on actual trading sessions.
- Handle overlapping trades and capital constraints.
- Distinguish gross returns, net returns and benchmark-relative returns.
- Test for both false positives and false negatives.
Deliverable: A validated research engine with reproducible unit tests and a report showing how corrections change existing strategy results.

Do not proceed to strategy promotion until the critical simulation defects have been addressed.
Phase 2 — Build a historical opportunity database
This is one of the most important additions I would make to your system.

Instead of starting with a technical indicator and asking whether it works, also start with historical stock movements and investigate what preceded them.

Tell your agent:
For every historically eligible stock on every trading date, build a point-in-time feature and outcome dataset containing the market, sector, industry, stock, fundamental, catalyst, liquidity and positioning conditions available on that date. Calculate subsequent outcomes over multiple trading horizons without allowing future information to enter the features.

Required outcome measurements
Measurement    Horizons
Forward stock return    1, 3, 5, 10, 21, 42, 63, 126, 252 sessions
Return versus market    All applicable horizons
Return versus sector    All applicable horizons
Return versus industry    All applicable horizons
Maximum favorable excursion    All applicable horizons
Maximum adverse excursion    All applicable horizons
Probability of reaching a target    Multiple target levels
Time to reach target    Trading sessions
Probability of breaching a stop    Multiple risk levels
Trend persistence    Across the holding period
Realized volatility    Across the holding period
Tradeability    Liquidity and execution availability
Include historical losers as well as winners.

This database will become the foundation of your strategy research, AI models, wave intelligence and opportunity ranking.
Phase 3 — Build a multidimensional Market Regime Engine
Do not allow your agent to classify the market using just the SPY 200-day moving average.

Tell your agent:
Build a multidimensional market regime classification engine that independently evaluates market direction, volatility, liquidity, breadth, credit conditions, risk appetite and trend strength. Make the output available to all strategies and ensure each historical classification uses only information available at that time.

Dimension    Possible classifications
Market direction    Strong bullish, bullish, neutral, bearish, strong bearish
Volatility    Low, normal, elevated, extreme
Breadth    Broad participation, narrow leadership, deteriorating
Market structure    Trending, ranging, breakout, reversal
Liquidity    Expanding, normal, contracting
Credit conditions    Improving, stable, deteriorating
Risk appetite    Risk-on, risk-off, mixed
Market transition    Recovery, acceleration, exhaustion, correction
Macro environment    Expansion, slowdown, inflationary stress, policy transition
The output should be a collection of measured characteristics, not necessarily just one regime label.

The research engine should then test whether a particular strategy's edge changes under these conditions.
Phase 4 — Build Sector and Industry Rotation Intelligence
A stock can have attractive technical characteristics but belong to a deteriorating industry.

Conversely, an emerging industry wave can generate opportunities across multiple stocks.

Tell your agent:
Build a hierarchical market-to-sector-to-industry-to-stock analysis engine. Measure absolute performance, relative performance, momentum acceleration, breadth, volume participation and leadership changes across multiple horizons.

Measurement    Logic
Sector relative strength    Sector return versus SPY
Industry relative strength    Industry return versus its sector and SPY
Rotation acceleration    Improvement in recent relative-strength measurements
Participation    Percentage of industry stocks advancing
Leadership    Identify strongest stocks participating in the movement
Emerging rotation    Previously weak groups beginning to outperform
Persistent rotation    Groups exhibiting sustained relative performance
Rotation exhaustion    Leadership weakening despite elevated prices
Catalyst propagation    Related stocks responding to shared developments
Divergence    Strong individual stocks within weak industries and vice versa
The platform should distinguish between an industry that is already strong and one that is becoming strong.

That distinction is especially useful for Wave Intelligence.
Phase 5 — Build a comprehensive Stock Intelligence Engine
Tell your agent:
Consolidate existing indicators and intelligence modules into a unified, timestamped stock feature store. Do not treat every indicator as an independent piece of evidence. Identify redundant features, missing data and the incremental predictive contribution of each feature group.

Use these dimensions:
Feature group    Measurements
Trend    Direction, slope, moving averages, directional strength
Momentum    Returns, acceleration, persistence, rate of change
Relative strength    Against market, sector and industry
Price structure    Support, resistance, breaks, consolidation
Volatility    ATR, realized volatility, compression, expansion
Volume    Relative volume, dry-up, abnormal participation
Liquidity    Dollar volume, spreads, estimated transaction costs
Fundamentals    Growth, profitability, valuation, cash flow, leverage
Earnings    Surprises, revisions, guidance, post-earnings behavior
Events    Catalysts, contracts, acquisitions, regulatory developments
News    Sentiment, novelty, relevance, materiality
Order flow    Buying and selling pressure, appropriately labeled proxies
Short positioning    Short interest, squeeze conditions, borrow constraints
Options    IV, skew, put/call activity, term structure where available
Risk    Beta, correlation, drawdown, downside volatility
Historical behavior    Previous comparable moves and subsequent outcomes
Each stock should have a comprehensive point-in-time intelligence profile.
Phase 6 — Convert individual trading rules into strategy families
This is where your existing strategy library needs to evolve.

Tell your agent:
Convert each strategy into a configurable strategy family with separate opportunity detection, applicability conditions, entry triggers, invalidation rules, exit policies, holding periods and risk-management logic. Preserve the original fixed-rule implementation as the baseline.

For example:
Strategy family    Candidate variations
Trend following    Early trend, established trend, trend acceleration
Momentum    Absolute, relative, residual, industry momentum
Pullback    Shallow, deep, moving-average, breakout-zone pullbacks
Breakout    Range, volume, volatility, retest-confirmed breakouts
Mean reversion    Overreaction, support bounce, volatility-adjusted reversal
Overnight    Strong close, earnings drift, overnight reversal
Event-driven    Earnings, guidance, news, corporate developments
Sector rotation    Industry leaders, emerging leaders, laggard catch-up
Relative value    Pairs trading, sector divergence, statistical arbitrage
Short strategies    Failed breakout, deterioration, negative catalyst, overextension
Investment    Value, quality, growth, turnaround, fundamental re-rating
Wave    Emerging, expanding, continuation and reacceleration waves
Do not create 50 arbitrary versions of each strategy. Define a limited set of economically meaningful variations and document the rationale before research.
Phase 7 — Build a Conditional Strategy Research Engine
This is the specific engine that should address your complaint about the current tests rejecting nearly everything.

Tell your agent:
For each strategy family, determine whether its effectiveness changes systematically according to market regime, industry conditions, stock characteristics, catalyst presence, volatility, liquidity and opportunity quality. Measure the incremental value of each condition using training data and independently validate the selected conditions.

For a breakout strategy, for example:
Illustrative conditional research results
Hypothetical average net trade returns, not measured results from your platform.-0.5%0%0.5%1%1.5%All breakoutsBullish marketLeading industryStrong volumeEarnings catalystPredefined combined…














The objective is to discover whether such relationships actually exist and survive independent testing.

The agent should report:
- Which conditions improve performance.
- Which conditions reduce performance.
- Which combinations provide incremental information.
- How often each setup occurs.
- Whether the improved result survives costs.
- Whether it survives unseen periods.
- Whether the sample is sufficiently large.
Research involving many tested factors requires stronger statistical controls because repeatedly searching combinations can produce apparently significant results by chance. 
nber.org


Do not simply let the agent discover profitable segments retrospectively and automatically promote them.
Phase 8 — Build an Opportunity Ranking and Prediction Engine
This should become the heart of your platform.

Suppose 400 stocks qualify for different trading strategies today.

Your system needs to determine which opportunities have the strongest evidence, not publish 400 equally important leads.

Tell your agent:
Build a persona-specific opportunity ranking engine that estimates probability of success, expected net return, expected downside, time to target, uncertainty, strategy applicability and execution feasibility. Compare simple ranking models against more advanced statistical and machine-learning models using independent out-of-sample evaluation.

Ranking inputs
Component    What it should measure
Setup quality    How closely the stock matches a validated setup
Regime compatibility    Whether market conditions support the strategy
Industry compatibility    Whether industry conditions support the opportunity
Catalyst quality    Evidence of a material development
Relative strength    Stock performance against comparable securities
Expected return    Estimated return distribution
Expected downside    Potential loss and adverse price movement
Risk-reward    Relationship between potential reward and downside
Strategy evidence    Historical and prospective validation quality
Model uncertainty    Confidence intervals around predictions
Execution quality    Liquidity, costs and entry feasibility
Portfolio compatibility    Correlation with existing opportunities
I would start with interpretable statistical models and then compare:
- Logistic regression
- Regularized linear models
- Gradient-boosted decision trees
- Learning-to-rank models
- Quantile regression
- Survival models for time to target
- Ensemble models, where independently justified
Do not assign arbitrary weights of 20% to trend, 15% to momentum, 10% to volume, and so on, and represent the result as a scientifically established probability.

Those weights would themselves need validation.
Expected trading expectancy
A simplified starting point is:
\[
E=P(W)\times \overline{W}-P(L)\times \overline{L}-C
\]

Where:
- \(P(W)\) = probability of a winning trade
- \(\overline{W}\) = expected average gain
- \(P(L)\) = probability of a losing trade
- \(\overline{L}\) = expected average loss
- \(C\) = expected trading costs
This formulation can be extended to account for the complete distribution of potential outcomes.

The system should assess expected return and downside, not just probability of winning.
Phase 9 — Build an Entry and Exit Optimization Framework
Finding a good stock and finding a good trade are different problems.

Tell your agent:
Separate opportunity detection from trade execution. For each strategy family, research appropriate entry, exit, invalidation and trade-management policies. Use executable historical prices, conservative fill assumptions and realistic transaction costs.

Entry methods    Exit methods
Next open    Fixed holding period
Next close    Fixed profit target
Breakout confirmation    ATR-based trailing stop
Pullback confirmation    Moving-average trailing exit
Breakout retest    Support breakdown
Limit entry    Trend invalidation
Intraday VWAP confirmation    Momentum deterioration
Opening-range breakout    Catalyst failure
Volume-confirmed entry    Partial profit-taking
Reversal confirmation    Time-based opportunity expiration
The engine should measure:
- Entry fill probability
- Missed opportunities
- Adverse movement after entry
- Improvement versus the baseline entry
- Realized versus theoretical reward
- Trading costs
- Sensitivity to slippage and delayed execution
Institutional research into asset-pricing strategies explicitly considers trading costs, price impact and portfolio construction because these can materially affect realized returns. 
aqr.com

Phase 10 — Build a centralized Portfolio and Risk Engine
Your system should not independently recommend 15 semiconductor stocks as though they are 15 unrelated opportunities.

Tell your agent:
Build a centralized portfolio allocation and risk engine that aggregates opportunities across strategies, personas and horizons. Detect duplicate exposures, contradictory signals, correlated positions and excessive market, sector or industry concentration.

Risk dimension    Required control
Individual stock    Maximum position exposure
Sector    Aggregate sector exposure
Industry    Aggregate industry exposure
Market    Beta-adjusted market exposure
Correlation    Detection of highly correlated positions
Portfolio    Gross exposure, net exposure and buying power
Volatility    Risk-budget allocation
Drawdown    Portfolio-level risk controls
Liquidity    Position size relative to tradeable volume
Event risk    Earnings and material upcoming catalysts
Short risk    Borrow availability, fees, recalls and squeeze exposure
Tail risk    Gap, crash and extreme-volatility scenarios
Signal conflicts    Conflicting long and short opportunities
Validate the complete portfolio, including days when no new opportunity is selected.
Phase 11 — Build the dedicated Wave Intelligence Engine
I would give this its own research framework rather than treat it as another momentum strategy.

Tell your agent:
Build a historical wave identification, prediction and lifecycle-management engine. Discover the conditions that precede significant stock movements over multiple horizons. Estimate the probability, remaining upside, downside and expected duration of emerging waves using only information available at the detection time.

It should have seven modules.
Module    Function
Historical Wave Labeler    Identify significant historical price movements
Wave Precursor Discovery    Identify what conditions existed before those movements
Wave Detection Model    Identify potentially emerging waves
Wave Classification    Determine type, direction and expected duration
Wave Lifecycle Engine    Track formation, ignition, expansion, consolidation and exhaustion
Wave Forecast Engine    Estimate remaining movement and downside
Wave Opportunity Generator    Convert validated wave predictions into persona-specific leads
Where Wave Intelligence should identify opportunities
Illustrative price movement. Early detection must be validated prospectively; the future peak cannot be used as an input.
The engine should test multiple horizons, particularly 21 and 42 trading sessions for your one-to-two-month wave concept.

Its principal research questions should be:
1. Can we identify emerging waves earlier than basic momentum indicators?
2. How many identified waves actually materialize?
3. How much potential upside remains after identification?
4. How much downside occurs before the desired move?
5. How much incremental value do earnings, news, industry rotation and options information add?
Phase 12 — Build Persona-Specific Lead Generation
Tell your agent:
Build separate opportunity-selection policies for each trader persona. Use the shared intelligence engines, but customize horizon, minimum liquidity, strategy eligibility, evaluation metrics, risk characteristics, refresh frequency and execution requirements.

Persona    Principal strategy families    Decision horizon    Refresh
Scalper    Microstructure, VWAP, order imbalance    Seconds–minutes    Live
Day trader    Opening range, gaps, catalysts, intraday momentum    Minutes–hours    Live
Overnight trader    Strong close, reversal, overnight catalysts    1–3 sessions    Intraday and EOD
Momentum trader    Breakouts, acceleration, relative strength    1–30 sessions    Intraday and EOD
Swing trader    Pullbacks, breakouts, reversal    3–30 sessions    Daily
Wave trader    Emerging and expanding waves    5–63 sessions    Daily
Position trader    Earnings drift, persistent trends, rotation    21–126 sessions    Daily and weekly
Investor    Growth, quality, value, fundamental re-rating    Months–years    Daily and event-driven
The same stock may generate opportunities for multiple personas with different entry prices, holding periods, targets and invalidation criteria.
Phase 13 — Build Institutional-Style Validation
This is where you determine whether the improved system genuinely has predictive power.

Tell your agent:
Implement a research promotion framework that separates hypothesis generation, model development, parameter selection, conditional strategy discovery, independent validation, portfolio simulation and prospective paper trading. Record every experiment, including failed ones. Prevent the agent from repeatedly accessing the final holdout while improving the model.

Research has specifically documented the risk of selecting historically successful backtests that subsequently fail out of sample. 
papers.ssrn.com

Validation lifecycle
1

Discovery
Identify candidate signals and economic rationales.

2

Training
Fit parameters, conditions and ranking models.

3

Walk-forward validation
Evaluate rolling historical unseen windows with appropriate purge periods.

4

Independent holdout
Evaluate the final frozen model without further tuning.

5

Execution-aware validation
Verify fills, costs, capital, risk and portfolio returns.

6

Prospective paper trading
Generate and timestamp leads before outcomes occur.

7

Promotion or rejection
Promote only when predefined evidence and economic requirements are satisfied.


Keep the strong statistical standards from your existing research lab. The improvement should be in what the hypothesis tests measure, not in making the pass requirements easier.
Phase 14 — Build a Continuous Learning and Feedback Engine
Your existing evidence ledger provides a good starting point.

Tell your agent:
Create an immutable record of every prediction and lead, including the information available when it was generated. Evaluate subsequent outcomes and identify which strategies, features, conditions and confidence levels are performing as expected or deteriorating.

Monitoring metric    Purpose
Daily and monthly net returns    Actual strategy performance
Expectancy    Average economic value per trade
Precision@K    Quality of top-ranked opportunities
Probability calibration    Accuracy of confidence estimates
Maximum drawdown    Downside risk
Profit factor    Relationship between gross gains and losses
Sharpe and Sortino ratios    Risk-adjusted performance
Regime performance    Identify changing strategy effectiveness
Feature drift    Detect changes in analytical inputs
Model drift    Detect degrading predictive relationships
Execution difference    Simulated versus paper/live achievable prices
Opportunity frequency    Detect changes in availability of quality setups
False wave predictions    Improve Wave Intelligence
Missed waves    Identify missing features and strategy coverage
The platform should be able to suspend deteriorating strategies, not automatically retrain them on recent losses until they appear profitable again.
Phase 15 — Make the Agent itself smarter
I would create specialized agent responsibilities rather than allow one general-purpose coding agent to make every research and implementation decision.
Agent    Responsibility
Quantitative Research Agent    Generates economically grounded hypotheses
Data Intelligence Agent    Evaluates available data and its quality
Market Regime Agent    Explains market conditions and transitions
Strategy Research Agent    Designs controlled experiments for strategy families
Opportunity Discovery Agent    Identifies promising candidate stocks
Wave Intelligence Agent    Researches emerging and persistent price movements
Catalyst Intelligence Agent    Investigates fundamental and news-driven catalysts
Independent Validation Agent    Challenges methodology and checks for overfitting
Risk Agent    Evaluates exposure, downside and tail risk
Portfolio Agent    Evaluates combinations of opportunities
Performance Agent    Tracks results and strategy deterioration
Research Orchestrator    Coordinates workflow and enforces promotion rules
The AI agents should generate hypotheses, challenge assumptions and explain findings. Deterministic code should calculate returns, execute simulations and enforce risk constraints.

In particular, the agent responsible for discovering a strategy should not have unrestricted access to the untouched validation dataset.
Phase 16 — Expand advanced market data capabilities
Capability    When to build
Historical options analytics    When evaluating options-based or options-informed strategies
Consolidated equity trade and quote analytics    When focusing on intraday opportunity quality
Level 2 order book intelligence    When researching genuine depth-based scalping strategies
Options trade-flow intelligence    When intraday options flow is an explicit research hypothesis
Institutional ownership intelligence    For position and investment research
Advanced execution simulation    Before relying on strategies sensitive to spread, latency and order queues
For your medium-term wave, swing and position-trading use cases, I would start with your existing EODHD and Schwab integrations along with the intelligence modules you already built.
3. What the final output should look like
Instead of a list of stocks meeting technical rules, require the platform to produce a complete trading opportunity assessment.
Example opportunity — XYZ
Fictional stock · Illustrative output format
Long candidate

Swing trader
Medium wave
Research candidate

Estimated holding horizon20–40 sessions

Wave lifecycleEarly expansion

Estimated target probability62%

Expected net return+4.8%

Proposed invalidation loss−5%

Research sample340 setups


Opportunity rationale
Improving industry relative strength

Emerging price and volume expansion

Positive earnings-related catalyst

Strong relative performance versus market

Orderly price consolidation before breakout

Trade plan
Reference price    $100
Candidate entry range    $99–101
Invalidation level    $95
Initial target    $111
Extended target    $120
Risk-reward at reference price    2.2:1 initial
All figures are hypothetical. A real lead should display calibrated uncertainty, applicable validation results, costs, data freshness and portfolio constraints. Stops are not guaranteed execution prices.
This is much more useful than a signal saying the stock is above its 50-day moving average.
4. Give your agent these standing operating instructions
I would copy the following into your coding agent's project-level instructions and require it to follow them throughout development.
Master instructions for the trading platform agent
 Copy instructions
Act as a senior quantitative researcher, portfolio risk manager, financial data engineer and software architect.

Your objective is to build a research-driven trading intelligence platform that identifies independently validated, executable, risk-adjusted opportunities across trader personas.

Mandatory principles:
1. Preserve existing functionality and historical research results.
2. Validate data and simulation integrity before researching profitability.
3. Never equate indicators or positive gross backtests with proven strategies.
4. Research market conditions, conditional applicability and opportunity quality.
5. Test controlled, economically justified strategy variations.
6. Register every experiment, including failures.
7. Prevent look-ahead, survivorship bias, data leakage and overfitting.
8. Use independent validation and realistic trading costs.
9. Measure absolute net returns, risk-adjusted returns, downside and uncertainty.
10. Require incremental evidence before adding features.
11. Do not lower standards to manufacture successful strategies.
12. Allow the system to return no qualifying opportunity.
13. Evaluate wave detection separately from wave trading profitability.
14. Make every lead reproducible and traceable to its supporting evidence.
15. Maintain the existing read-only Schwab integration.
16. Complete each phase and provide evidence, tests and acceptance criteria before progressing.

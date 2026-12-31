# Feedback from the user on how strategies are tested, 2026-12-30, word for word

I think you have identified potentially one of the biggest methodological problems in your entire platform.

After reading how these tests were designed, I would revise my earlier assessment of the failed strategies in the audit.

The test is not necessarily wrong mathematically. It is answering a much narrower question than the one you are actually trying to solve.

You are trying to build a trading intelligence platform that identifies the best opportunities for different trader personas, under different market conditions.

Your current test is essentially asking:
If I blindly trade every stock that satisfies a fixed technical rule, using the same entry, exit and allocation methodology across different market environments, will I consistently outperform the average stock?

Those are two fundamentally different objectives.

I would preserve your existing tests as baseline experiments, but I would not allow them to be the final authority on whether a strategy has value.
1. How do professional traders make money?
Professional traders and money managers do not all make money, and even profitable traders do not necessarily outperform passive investments.

However, there is evidence that trading skill exists. A study of Taiwanese day traders from 1992 to 2006 found that previously top-ranked traders continued to outperform previously low-ranked traders, even after trading fees. Meanwhile, research into diversified trend-following strategies has documented historical profitability across several asset classes and extended periods. 
papers.ssrn.com+1


On the other hand, S&P's 2025 Persistence Scorecard found that 79% of active large-cap US equity funds underperformed the S&P 500 that year. 
S&P Dow Jones Indices


So the correct conclusion is neither that trading strategies don't work nor that professional traders have guaranteed profitable formulas.

The distinction is how strategies are selected, combined, executed and managed.
Dimension    Your current test    Sophisticated trading approach
Opportunity selection    Every qualifying stock    Selectively ranked opportunities
Market environment    All environments combined    Regime-specific decision-making
Sector    Often ignored    Sector leadership and relative performance
Catalyst    Usually ignored    Earnings, news, fundamental changes and positioning
Entry    Next day's close    Strategy-specific entry and confirmation
Exit    Generally fixed holding period    Invalidation, trailing stops, profit targets or time exits
Capital allocation    Equal amounts    Based on risk, liquidity and portfolio constraints
Strategy selection    Same rule continuously    Different strategies for different conditions
No-trade decision    Limited    Abstain when conditions are unfavorable
Performance    Relative to average stock    Absolute profitability, risk-adjusted return and appropriate benchmark
Your existing methodology can easily reject a strategy that has value under specific circumstances but performs poorly when applied indiscriminately.
2. My assessment of each of your nine testing assumptions
Step    Assessment    What I would change
1. Stock universe    Too restrictive for some strategies    Create separate liquidity, market cap and volatility universes. A scalper, swing trader and investor should not necessarily analyze the same universe.
2. Historical period    Reasonable starting point    Also evaluate bull, bear, sideways, high-volatility, low-volatility and recovery regimes. Use rolling walk-forward validation.
3. One fixed rule    Too restrictive as the only experiment    Test a controlled family of economically reasonable parameter configurations. Select parameters on training data, then freeze them for independent testing.
4. Signal at closing price    Valid for certain strategies    Introduce intraday, hourly, daily, weekly and monthly signal generation according to persona.
5. Entry at next day's close    Major limitation    Separate next-open, breakout-confirmation, pullback, retest and limit-entry methodologies. Simulate whether each entry was actually executable.
6. Fixed holding period    Major limitation    Evaluate fixed-duration, dynamic, trailing, volatility-based, structural and thesis-invalidation exits.
7. Every qualifying stock    Major limitation    Test ranked selections, minimum quality thresholds, top-N opportunities and portfolio-level constraints.
8. Average-stock benchmark    Useful but incomplete    Measure absolute net return, risk-adjusted return, appropriate benchmark outperformance and incremental signal value separately.
9. Pass mark of t ≥ 3 in a strict two-period test    Defensible for final promotion, too restrictive as the sole research gate    Introduce multiple evidence maturity stages and distinguish conditional strategies from universal ones.
The biggest issues, in my opinion, are steps 3, 5, 6, 7 and 8.
3. Why testing every stock can conceal a profitable setup
Imagine that your trend pullback strategy generates 100 opportunities.

Your intelligence platform could potentially distinguish the highest-quality opportunities from the weakest opportunities.
Hypothetical strategy profitability by opportunity quality
Illustrative numbers, not actual backtest results.-2%0%2%4%Best 20Next 20Middle 20Next 20Worst 20













Trading every opportunity+0.20%
Average return per trade
Trading highest-ranked opportunities+2.00%
Average return per trade


If the average stock gained 0.4%, your existing test would reject the entire strategy.

But a system capable of correctly identifying the best 20 opportunities before their outcomes are known could potentially retain the valuable part of that strategy.

Of course, the ranking methodology itself must be independently tested. We cannot simply select historical winners retrospectively and call that an edge.

This is precisely why I would introduce an Opportunity Quality Ranking Engine.
4. Profitability and outperformance are not the same thing
Your trend pullback example reported an average return of +0.3%.

That does not automatically make the strategy unprofitable.

Consider these hypothetical results:
Strategy    Annual return    Maximum drawdown    Market exposure
Buy and hold market    15%    30%    100%
Selective trading strategy    12%    8%    40%
Market-neutral strategy    9%    5%    Low
The second and third strategies underperformed the market in absolute annual returns. But they could still have value because of their different risk and exposure profiles.

Professional money managers may be optimizing for:
- Absolute return
- Risk-adjusted return
- Capital preservation
- Maximum drawdown
- Consistency of returns
- Low correlation with the market
- Downside protection
- Capital efficiency
- Portfolio diversification
- Benchmark outperformance
Your platform needs to evaluate all these objectives separately.
5. Win rate should not be the principal measure of success
Your trend pullback strategy had a 46% win rate. That alone tells me very little about its economic viability.

A strategy can lose more often than it wins and still be profitable if average winning trades are larger than average losing trades.
Trading expectancy calculator
Assumes an average losing trade of 1R, where R represents a unit of risk.Win rate46%

Average winning trade2.0R

Average trading costs0.10R

Expected net profit per trade+0.28R
Positive expectancy under these assumptions.
At a 46% win rate, the average winning trade needs to be approximately 1.17 times larger than the average losing trade to break even before costs.

Your example's 2R target is not necessarily its actual average winning return, because time exits, gaps and early exits can change realized outcomes.

I would therefore measure the complete distribution of realized returns rather than dismiss a strategy based on a 46% hit rate.
6. How I would redesign your trend pullback strategy
Instead of treating trend pullback as one fixed rule, I would treat it as a strategy family.
Component    Candidate logic to research
Primary trend    Moving averages, trend slope, higher highs and lows
Trend quality    Directional consistency, ADX, regression fit
Market regime    Bull, recovery, sideways, bear
Industry support    Leading, improving or weakening industry
Relative strength    Performance versus SPY and industry peers
Pullback depth    Percentage, ATR units or retracement of previous advance
Pullback quality    Orderly decline versus aggressive selling
Volume behavior    Volume contraction during pullback
Catalyst    Earnings, guidance, contracts, other material developments
Support    Moving averages, previous breakout zone, price structure
Confirmation    Reversal candle, price breakout, volume expansion
Entry    Next open, conditional breakout, retest or limit entry
Stop    Structural invalidation or volatility-adjusted
Profit taking    Fixed targets, trailing stops or partial exits
Holding period    Event-driven, fixed-duration or dynamic
Opportunity ranking    Relative quality versus other available setups
Risk management    Position sizing, liquidity, correlation and portfolio exposure
Rather than testing all possible combinations indiscriminately, I would test incremental improvements.
Experiment    Question
A    Does the basic trend pullback setup have an edge?
B    Does restricting it to rising market regimes improve it?
C    Does industry leadership add predictive value?
D    Does strong relative strength improve selection?
E    Does catalyst confirmation improve outcomes?
F    Does a better entry methodology improve outcomes?
G    Does dynamic exit management improve outcomes?
H    Does ranking the opportunities improve outcomes?
I    Does the complete strategy produce positive net portfolio returns out of sample?
This would tell you not just whether a strategy works, but which specific components contribute to profitability.

The selection process must occur on training and validation data, with a final untouched test period. Otherwise, the extra flexibility will create overfitting rather than an improved strategy.
7. Market-regime-specific strategy testing
I strongly recommend building a strategy applicability matrix.

Different market environments create different types of opportunities.
Illustrative strategy–regime hypotheses
Candidate relationships to validate, not established profitability results.Strategy    Bull    Bear    Range    Recovery    High vol.
Trend following    H    M    L    H    M
Momentum breakout    H    M    L    H    M
Pullback long    H    L    M    H    L
Mean reversion    M    M    H    M    M
Downtrend short    L    H    L    L    M
Gap fade    M    M    H    M    M
Volatility breakout    M    M    M    H    H
Pairs trading    M    M    H    M    M
Earnings drift    M    M    M    H    M
Distressed reversal    L    L    M    H    L
H — High applicability
M — Conditional
L — Low applicability


Why should a bullish breakout strategy be required to generate profitable trades in a falling market?

It may be much more valuable to demonstrate that:
- It produces positive returns during particular market regimes.
- Those regimes can be identified in real time.
- It correctly refrains from trading outside those regimes.
- Its full portfolio performance survives realistic costs and regime-classification errors.
The regime must be identifiable using information available at the time, not a hindsight classification.
8. The testing methodology for Wave Intelligence is fundamentally different
I disagree with concluding that your Wave Intelligence will not produce value on the basis of blanket momentum or technical-indicator tests.

That conclusion is premature.

Wave Intelligence is fundamentally a rare-event detection, prediction and lifecycle-management problem.

Imagine that there are 2,000 eligible stocks, but only 100 will appreciate significantly over the next 42 trading sessions.

Your system does not need all 2,000 stocks to perform well.

It needs to identify a useful subset of those 100 stocks, early enough to capture meaningful remaining upside, while controlling the costs and risks of false positives.

Given your background in risk and fraud, this should be very familiar to you.
Fraud detection    Wave Intelligence
Transaction    Stock-date observation
Actual fraud    Stock subsequently experiences a meaningful wave
Fraud detection model    Wave detection model
Risk indicators    Technical, fundamental, catalyst and flow features
False positive    Predicted wave that fails to materialize
False negative    Meaningful wave that was missed
Precision    Proportion of identified wave candidates that materialize
Recall    Proportion of actual waves detected
Detection latency    How late into the wave the stock was identified
Financial loss prevented    Net tradable return captured
An example of how to test wave detection
Wave detection evaluation
Hypothetical universe: 2,000 stocks, 100 subsequently experience a wave.Stocks identified by the system50

Correctly identified waves30

True positives30
Correct wave detection

False positives20
Incorrect wave detection

False negatives70
Waves missed

True negatives1880



Precision60.0%

Recall30%

Lift vs base rate12.0x



In the default example, the platform achieves 60% precision against a natural base rate of 5%.

That would be an interesting predictive result.

But it still does not prove profitability. You would then need to test executable entry prices, remaining upside, false-positive losses, portfolio concentration and transaction costs.
Wave Intelligence evaluation metrics
Metric    What it measures
Precision@10, @25, @50    Quality of the highest-ranked wave candidates
Recall    Percentage of significant waves detected
Detection delay    How early the platform identified the move
Remaining upside    How much of the move occurred after detection
Maximum favorable excursion    Best price appreciation after entry
Maximum adverse excursion    Worst adverse move after entry
Time to target    How quickly the wave develops
Wave duration accuracy    Accuracy of estimated wave duration
False breakout rate    Percentage of emerging waves that fail
Relative return    Performance versus sector and market
Probability calibration    Whether predicted probabilities match observed outcomes
Realized net expectancy    Whether the complete trading strategy is economically viable
This is a completely different research objective from testing whether all stocks above their 200-day moving average outperform the average stock.
9. I would introduce nine layers of strategy testing
Your current platform predominantly uses a signal-level research test. I would expand it into a comprehensive validation framework.
Layer    Test    Objective
1    Data and implementation integrity    Ensure the simulator produces correct results
2    Individual signal testing    Identify whether particular features contain predictive information
3    Base strategy testing    Establish the performance of the simplest strategy
4    Conditional strategy testing    Identify which market, industry and stock conditions support the strategy
5    Opportunity ranking testing    Determine whether the highest-ranked setups outperform weaker setups
6    Entry and exit testing    Evaluate how signals can be converted into executable trades
7    Risk and portfolio testing    Determine performance under realistic capital, exposure and cost constraints
8    Independent validation    Test the frozen strategy on previously unseen data
9    Forward and paper testing    Evaluate performance under real-time conditions without risking capital
Strategy hypothesisBaseline testConditional edge discoveryOpportunity rankingEntry and exit simulationPortfolio and risk simulationIndependent validationEvidence sufficient?Forward paper testingArchive or revise hypothesisOngoing performancemonitoringYesNo





Passing an early research layer should not automatically promote a strategy into live trading. Equally, failing one fixed baseline should not automatically eliminate the entire strategy family.
10. Validate the testing engine itself
The fact that you found a bug that skips stocks qualifying in consecutive months is significant.

Before adding more strategies, I would perform the following tests against the research engine itself.
Test    Expected outcome
Synthetic injected profitable signal    Engine correctly detects a deliberately constructed edge
Synthetic losing signal    Engine correctly identifies negative expectancy
Random signal    False discovery rate remains within the expected statistical limits
Known entry and exit prices    Manually calculated returns match system returns
Consecutive monthly qualifications    No unintended skipped observations
Overlapping holdings    Capital and statistical dependence handled correctly
Conditional profitable strategy    Engine detects a strategy that only works within a specified regime
Ranked synthetic opportunities    Higher-ranked opportunities demonstrably outperform lower-ranked ones
Missing market data    Does not invent executable prices or returns
Corporate actions    Splits and dividends do not generate artificial profits
Trading costs    Net performance accurately reflects friction
Look-ahead test    Historical signal remains unchanged if future data is removed
Benchmark reconciliation    Strategy and benchmark use identical measurement windows
Independent strategy reconstruction    Results match a separately implemented calculation
I would also implement several published strategy methodologies as positive-control research experiments, while recognizing that a documented historical premium may not persist in your particular universe and period.

If your research engine cannot identify a deliberately injected edge, you should not trust it to reject real-world strategies.
11. Replace the binary pass/fail classification
I would introduce a strategy evidence lifecycle.
Status    Meaning
Hypothesis    Strategy identified but not tested
Research candidate    Economically plausible, requires research
Conditional edge    Shows evidence within specified conditions
Promising    Positive results but insufficient independent evidence
Under validation    Testing ranking, execution and economic viability
Historically validated    Passed independent historical validation
Forward validated    Demonstrated acceptable prospective paper performance
Rejected    Sufficient evidence of no economically usable edge in the tested specification
Inconclusive    Insufficient data, statistical power or sample size
Suspended    Previously validated but currently deteriorating
A strategy that produces a statistically insignificant result is not necessarily a proven failure. It may be inconclusive.

At the same time, I would not lower statistical standards merely to make more strategies pass. That would undermine the credibility of the entire platform.
12. What your platform should ultimately be testing
In my opinion, your trading system should have five distinct decision-making engines.
Engine    Responsibility
Market Intelligence Engine    What is happening in the overall market?
Strategy Applicability Engine    Which strategies are appropriate under current conditions?
Opportunity Intelligence Engine    Which stocks present the strongest opportunities?
Trade Management Engine    What entry, exit and risk-management methodology is appropriate?
Portfolio Optimization Engine    Which combination of opportunities makes sense at the portfolio level?
The overall trading decision is a combination of these engines, not just one indicator firing a signal.
My conclusion
I would instruct your coding agent to reclassify all existing failed strategy results as baseline test results, without deleting or altering them, and build the expanded validation framework described above.

Then I would test existing strategies again before developing dozens of additional ones.

I'm not a financial advisor, and a better research framework cannot guarantee trading profits. But it can help establish much more credible evidence of whether an opportunity is genuinely exploitable.

Your platform should not merely determine whether a trading strategy works. It should determine when it works, why it works, for which stocks it works, how to identify its best opportunities, and when to stop using it.

# The user's strategy notes, part 2: strategies 41 to 100, pasted 2026-12-30

Reference, saved word for word. Weights and examples are starting points to test, not results.

Yes. The previous 40 strategies cover many traditional trading approaches, but they are still heavily oriented toward price action, momentum and trend following.

If we want to build an institutional-grade multi-strategy agentic trading platform, we should expand beyond technical analysis into market microstructure, liquidity, institutional positioning, derivatives, macroeconomics, behavioral finance, fundamental analysis, statistical arbitrage and intermarket relationships.

Professional money managers generate alpha from multiple sources. Some strategies do not require predicting market direction at all.
1. What should we look at besides trend?
I would establish the following 25 independent analytical dimensions within the market intelligence layer of your trading platform. These are distinct analytical categories, although their underlying signals may be correlated.
#    Analytical dimension    What to analyze    What it tells us
1    Trend    Market structure, moving averages, slopes    Direction of price movement
2    Momentum    Rate of change, acceleration, deceleration    Strength and sustainability of movement
3    Volatility    ATR, realized volatility, implied volatility    Expected magnitude of movement
4    Liquidity    Bid-ask spread, market depth, turnover    Ability to enter and exit positions
5    Volume    Relative volume, volume profile, abnormal volume    Participation and conviction
6    Order flow    Aggressive buyers and sellers, cumulative volume delta    Immediate buying and selling pressure
7    Market microstructure    Order book, absorption, execution patterns    Short-term supply-demand imbalance
8    Market breadth    Advance-decline ratio, new highs/lows    Whether market movement is broadly supported
9    Relative strength    Stock vs sector vs benchmark    Where capital is outperforming
10    Sector rotation    Sector leadership and capital flows    Where market leadership is shifting
11    Institutional positioning    Futures positioning, fund holdings, reported flows    Potential positioning imbalances
12    Options positioning    Gamma exposure estimates, open interest, skew    Potential hedging pressure and tail risks
13    Short positioning    Short interest, days to cover, borrowing costs    Squeeze and crowded-short potential
14    Sentiment    News, surveys, social media, analyst sentiment    Market expectations and psychology
15    Fundamental quality    Revenue, margins, profitability, cash flow    Underlying business strength
16    Valuation    P/E, EV/EBITDA, DCF, free cash flow yield    Potential mispricing
17    Earnings expectations    Consensus estimates, revisions, guidance    Changes in expected business performance
18    Catalysts    Earnings, approvals, contracts, corporate events    Potential triggers for repricing
19    Macroeconomics    Inflation, GDP, employment, monetary policy    Economic environment
20    Financial conditions    Interest rates, credit spreads, funding stress    Availability and cost of capital
21    Intermarket relationships    Bonds, equities, commodities, currencies    Cross-asset confirmation and divergence
22    Seasonality    Calendar effects, recurring trading patterns    Time-dependent statistical opportunities
23    Statistical relationships    Cointegration, correlations, residual returns    Relative mispricing
24    Crowding    Concentrated ownership and correlated positioning    Vulnerability to forced liquidation
25    Market regime    Combined market conditions    Which strategies are appropriate
The distinction is important. A stock can have a strong bullish trend but also be extremely overvalued, overcrowded, overextended and vulnerable to an earnings disappointment.

A trend-only system might generate a buy signal. A comprehensive system would recognize the asymmetric downside risk.
2. Additional professional trading strategies
I would expand the previous 40 strategies by adding another 60, bringing the total research library to 100 trading strategies.

These are strategy candidates, not 100 independently proven sources of alpha. Some overlap, and others require institutional infrastructure or specialized data.
A. Liquidity and market microstructure strategies
These strategies attempt to understand supply and demand at the execution level.
#    Strategy    Trading logic
41    Liquidity vacuum    Identify areas of limited order book depth where price may move rapidly
42    Volume profile breakout    Trade movement beyond historically high-volume price regions
43    Point of control reversion    Trade temporary deviations from the price with the highest traded volume
44    Anchored VWAP strategy    Evaluate price relative to VWAP anchored to earnings, major highs or lows
45    Cumulative delta divergence    Detect disagreement between price movement and aggressive order flow
46    Iceberg order detection    Identify possible replenishing liquidity through repeated executions
47    Auction imbalance trading    Analyze opening and closing auction imbalances
48    Low-volume node traversal    Trade movement through price regions with historically limited volume
49    Supply-demand zone retest    Trade reactions around areas of previous significant buying or selling
50    Liquidity replenishment    Identify whether available liquidity repeatedly replenishes after aggressive trades
Example: Order flow absorption
Illustration: aggressive selling repeatedly fails to push price below a support region.
The logic is that sellers continue aggressively selling, but price stops declining. This may indicate that opposing buyers are absorbing the supply.

A sophisticated trading system would detect the imbalance and wait for confirmation rather than assume that absorption guarantees a reversal.
B. Options and derivatives-driven strategies
Options markets can provide information about expected volatility, hedging demand and positioning.
#    Strategy    Trading logic
51    Gamma exposure regime    Estimate whether dealer hedging may amplify or dampen price movement
52    Options strike breakout    Monitor price movement through heavily positioned option strikes
53    Gamma squeeze    Identify conditions where hedging demand may reinforce upward movement
54    Unusual options activity    Detect abnormal options transactions and investigate their context
55    Volatility risk premium    Trade differences between implied and expected realized volatility
56    Volatility term structure    Exploit relative pricing differences between option maturities
57    Volatility skew    Analyze relative pricing of downside and upside protection
58    Earnings volatility    Trade discrepancies between expected and option-implied earnings movement
59    Dispersion trading    Trade differences between index volatility and constituent volatility
60    Delta-neutral volatility trading    Seek returns from volatility rather than directional price movement
Example: Gamma exposure regime
Positive dealer gamma
Hedging may dampen price movement.Potentially favorable for mean reversion.


Negative dealer gamma
Hedging may amplify price movement.Potentially favorable for momentum.



Dealer positioning is generally estimated rather than directly observed. The system should treat gamma exposure as a probabilistic input, not a guaranteed forecast.
C. Institutional positioning and capital flow strategies
#    Strategy    Trading logic
61    ETF flow momentum    Identify persistent capital flows into or out of sectors
62    Institutional ownership changes    Analyze changes in reported institutional holdings
63    Insider transaction strategy    Evaluate meaningful insider purchases and sales
64    Corporate buyback strategy    Analyze announced and executed share repurchases
65    Short squeeze    Identify crowded short positions with improving price and catalysts
66    Crowded long unwind    Detect highly concentrated positions beginning to deteriorate
67    Index inclusion    Analyze anticipated passive fund demand from index additions
68    Index rebalancing    Identify mechanical buying and selling associated with index changes
69    Forced liquidation    Detect selling potentially driven by leverage or funding constraints
70    Futures positioning    Analyze changes in commercial and speculative futures positioning
The underlying principle is that not all market participants trade because of changes in fundamental value.

Some trade because they are required to rebalance, hedge, meet redemptions or reduce leverage. These flows can create temporary opportunities.

However, institutional holdings reports are delayed, and public data generally cannot identify the precise reason for a particular trade.
D. Behavioral finance and sentiment strategies
#    Strategy    Trading logic
71    Sentiment divergence    Detect improving sentiment without corresponding price appreciation, or vice versa
72    Panic reversal    Identify extreme fear followed by stabilization
73    Euphoria exhaustion    Detect excessive optimism combined with deteriorating market structure
74    News overreaction    Identify price moves disproportionate to estimated fundamental impact
75    News underreaction    Identify material information not yet fully reflected in price
76    Narrative momentum    Track the emergence and acceleration of investment themes
77    Analyst sentiment reversal    Detect meaningful changes in analyst recommendations and estimates
78    Expectations mismatch    Identify divergence between market expectations and actual results
79    Retail sentiment extremes    Use extreme retail positioning as a conditional contrarian signal
80    Disposition-effect strategy    Research predictable behavior around investors' gains and losses
Example: Expectations mismatch
A company can report excellent earnings and still decline. Conversely, a struggling company can report poor earnings and rally.
Company    Expected earnings growth    Actual growth    Surprise    Potential reaction
A    40%    30%    −10 pp    Bearish
B    −20%    −5%    +15 pp    Bullish
C    10%    25%    +15 pp    Bullish
D    30%    30%    0 pp    Depends on guidance
The market trades changes in expectations, not simply whether a company is doing well.

An AI-powered expectations engine could be particularly valuable here.
E. Macroeconomic and intermarket strategies
#    Strategy    Trading logic
81    Interest rate sensitivity    Trade assets according to changes in interest rate expectations
82    Yield curve strategy    Analyze steepening and flattening of the yield curve
83    Credit spread divergence    Detect disagreement between equity markets and corporate credit
84    Dollar sensitivity    Trade assets according to changing US dollar conditions
85    Commodity-equity divergence    Identify disconnects between commodity prices and related producers
86    Inflation regime strategy    Allocate according to inflation direction and economic growth
87    Monetary policy surprise    Trade repricing after unexpected central bank decisions
88    Global market lead-lag    Analyze information transmission across international markets
89    Financial conditions strategy    Adjust exposure as financing conditions tighten or loosen
90    Risk-on/risk-off rotation    Allocate across assets according to changing risk appetite
Example: Credit-equity divergence
Illustrative normalized market signalsEquity indexCredit market strength

84919810511212345678













Credit conditions deteriorate while equities initially continue rising.
If equities continue rallying while credit spreads widen, the rally may be more vulnerable than price action suggests.

This does not necessarily generate an immediate short signal. It can instead trigger reduced position sizes, tighter exposure limits or additional confirmation requirements.
F. Event-driven and advanced quantitative strategies
#    Strategy    Trading logic
91    Merger arbitrage    Trade the spread between acquisition price and current market price
92    Spin-off investing    Identify mispricing associated with corporate separations
93    Restructuring strategy    Analyze changes in business structure, debt and profitability
94    Regulatory catalyst    Evaluate repricing associated with regulatory decisions
95    Residual momentum    Identify momentum after removing market and factor exposure
96    Factor rotation    Adjust exposure to value, growth, quality and momentum factors
97    Statistical lead-lag    Identify assets whose movements historically precede related assets
98    Calendar and seasonality    Research recurring month-end, quarter-end or seasonal patterns
99    Cross-asset carry    Seek compensation from yield and financing differentials
100    Machine learning ensemble    Combine validated predictive models across multiple alpha sources
Merger arbitrage, short volatility and carry strategies can produce frequent small gains while remaining exposed to occasional substantial losses. Their historical win rates can conceal significant tail risk.
3. Understand the fundamental sources of trading alpha
Rather than viewing all 100 strategies independently, I would organize them around the economic reasons why a trading opportunity might exist.
Alpha source    Why the opportunity exists    Example
Persistence    Information and capital are incorporated gradually    Momentum
Mean reversion    Temporary deviations from equilibrium    Pairs trading
Information    Market has not fully processed new information    Earnings drift
Behavioral bias    Investors overreact or underreact    Panic reversal
Structural flows    Participants are required to transact    Index rebalancing
Liquidity    Participants pay for immediate execution    Market making
Risk premium    Investors receive compensation for bearing risk    Carry, value
Relative mispricing    Related assets are priced inconsistently    Statistical arbitrage
Volatility mispricing    Expected uncertainty differs from market pricing    Volatility trading
Fundamental change    Business prospects improve or deteriorate    Turnaround investing
Macro repricing    Economic expectations change    Interest rate strategies
Market constraints    Leverage, regulations or mandates force decisions    Forced liquidation
Every strategy should have a documented economic hypothesis explaining why its edge should exist and why it might persist.
4. Trend, momentum, volatility and liquidity are different
A sophisticated platform must not confuse these concepts.
Trend
Which direction is price moving?

Momentum
How quickly is price movement accelerating?

Volatility
How large are the price fluctuations?

Mean reversion
How far is price from its estimated equilibrium?


For example, a stock could have a positive trend, declining momentum, increasing volatility and deteriorating liquidity.

That combination may indicate a vulnerable trend, even though the moving averages remain bullish.
5. Detect market conditions before selecting strategies
Instead of simply having bullish, bearish and sideways regimes, I would classify the market across multiple dimensions.
Dimension    Possible states
Direction    Bullish, bearish, neutral
Trend strength    Weak, moderate, strong
Momentum    Accelerating, stable, decelerating
Volatility    Compressed, normal, elevated, extreme
Liquidity    Abundant, normal, deteriorating, stressed
Breadth    Expanding, stable, narrowing
Positioning    Balanced, crowded long, crowded short
Sentiment    Panic, pessimism, neutral, optimism, euphoria
Macro    Expansion, slowdown, recession, recovery
Monetary policy    Easing, neutral, tightening
Credit conditions    Improving, stable, deteriorating
Market leadership    Broad-based, concentrated, rotating
Catalyst environment    Quiet, anticipated event, unexpected shock
Trend maturity    Emerging, established, extended, exhausted
Correlation    Diversified, normal, highly correlated
This enables more nuanced strategy selection.
Interactive strategy selection example
Market regime and strategy selector
Change the market conditions to see how strategy suitability could change.Market directionBullishSidewaysBearish

VolatilityCompressedNormalElevated

LiquidityHealthyStressed

Market breadthExpandingNarrowing

Market positioningBalanced
Crowded long
Crowded short

Strategy suitability
Trend pullback

High


Relative strength

Moderate


Market-neutral pairs

Moderate


Volatility breakout

Low


Mean reversion

Low


Capital preservation / no trade

Low


Short momentum

Unfavorable


Crowded-position reversal

Unfavorable


Illustrative heuristic rules, not backtested strategy rankings or live trading recommendations.
In production, the strategy selection engine should learn from historical performance under comparable market conditions, rather than relying entirely on manually assigned rules.
6. Build dedicated market intelligence engines
For your agentic trading platform, I would establish 20 specialized analytical engines. Each engine should produce structured signals that can be consumed by multiple trading agents.
#    Intelligence engine    Primary output
1    Trend intelligence    Direction, strength, maturity
2    Momentum intelligence    Acceleration, deceleration, divergence
3    Volatility intelligence    Volatility regime and expected movement
4    Liquidity intelligence    Liquidity availability and execution risk
5    Order flow intelligence    Buying and selling pressure
6    Volume intelligence    Abnormal participation and volume profile
7    Market breadth intelligence    Participation and concentration
8    Relative strength intelligence    Stock and sector rankings
9    Institutional flow intelligence    Estimated capital flows and positioning
10    Options intelligence    Gamma, skew, implied volatility
11    Short interest intelligence    Squeeze potential and short crowding
12    Sentiment intelligence    Sentiment direction, intensity and change
13    News and catalyst intelligence    Event classification and estimated impact
14    Earnings intelligence    Earnings surprises and expectation changes
15    Fundamental intelligence    Business quality and growth
16    Valuation intelligence    Estimated fair value and mispricing
17    Macro intelligence    Economic and monetary regime
18    Intermarket intelligence    Cross-asset confirmation and divergence
19    Statistical intelligence    Anomalies and relative mispricing
20    Market regime intelligence    Integrated market state classification
These engines should be reusable. For example, the volatility intelligence engine should serve the scalping agent, day trading agent, swing trading agent and portfolio risk engine.
7. Opportunity intelligence: what should the system predict?
Most retail trading systems attempt to predict one thing: whether a stock will go up or down.

I would have the platform generate multiple predictions for every opportunity.
Prediction    Example output
Direction probability    65% probability of upward movement
Expected return    +2.4% over five trading days
Expected downside    −1.2%
Expected volatility    3.5% over the holding period
Target hit probability    58%
Stop hit probability    30%
Expected holding period    3–5 trading days
Trend continuation probability    72%
Trend reversal probability    28%
Breakout failure probability    25%
Gap risk    Elevated
Liquidity risk    Low
Catalyst impact    Moderately positive
Strategy suitability    High
Execution cost    Estimated 8 basis points
Expected net trading edge    Positive
Model uncertainty    Moderate
These are hypothetical outputs. Probabilities should only be presented as such after appropriate model training, validation and calibration.

The platform should also estimate maximum favorable excursion (MFE) and maximum adverse excursion (MAE) to understand how much a trade typically moves in favorable and unfavorable directions before exiting.
8. Look at asymmetric opportunities, not just direction
This is another important dimension that many traders miss.

Consider three hypothetical opportunities:
Metric    Opportunity A    Opportunity B    Opportunity C
Probability of success    80%    45%    65%
Potential gain    1%    8%    4%
Potential loss    6%    2%    2%
Expected return    −0.4%    +2.5%    +1.9%
Reward-to-risk    0.17:1    4:1    2:1
Expected return before trading costsOpportunity A

-0.4%


Opportunity B

+2.5%


Opportunity C

+1.9%



Opportunity B has the lowest probability of success but the highest expected return under these assumptions.

This is why the opportunity ranking engine should optimize for expected risk-adjusted returns rather than simply ranking stocks by bullishness or probability of going up.
9. Different trading styles require different intelligence
Not every analytical dimension is equally important for every trader.
Illustrative importance by trading styleCritical
High
Moderate
Low


For example, valuation is critical for a long-term investor but relatively unimportant for someone attempting to capture a 30-second price movement.
10. Comprehensive trading decision architecture
I would now expand the architecture of your platform into the following planes.
1. Data and Feature Plane
Market data · Alternative data · Options · News · Fundamentals · Macro
2. Market Intelligence Plane
Trend & momentum


Volatility & liquidity


Volume & order flow


Options & positioning


Fundamentals & valuation


Macro & intermarket


Sentiment & catalysts


Statistical anomalies


Market breadth




3. Market Regime and Forecasting Plane
State classification · Probabilities · Return forecasts · Uncertainty
4. Multi-Strategy Alpha Plane
Scalping


Day trading


Momentum


Swing trading


Position trading


Investing


Statistical arbitrage


Event-driven


Macro & volatility



100 candidate strategies in a versioned strategy registry
5. Opportunity Evaluation Plane
Expected return · Risk · Signal conflicts · Ranking · Confidence
6. Portfolio Construction and Capital Allocation
Strategy weighting · Position sizing · Diversification · Hedging
7. Independent Risk and Governance Plane
Pre-trade controls · Exposure limits · Kill switches · Approvals
8. Execution Plane
Order management · Routing · Fill optimization · Reconciliation
9. Research, Evaluation and Learning Plane
Backtesting · Attribution · Drift detection · Strategy promotion and retirement
Controlled feedback into research and strategy development

The risk and governance plane should actually operate across all planes, not merely at the final pre-trade stage.
11. Strategy lifecycle management
You should not simply implement 100 strategies and allow all of them to trade.

Every strategy should go through a controlled lifecycle.
Stage    Requirement
1. Hypothesis    Document why the trading edge should exist
2. Specification    Define exact entry, exit and invalidation logic
3. Data validation    Verify completeness, quality and point-in-time availability
4. Backtesting    Evaluate historical performance after costs
5. Out-of-sample testing    Evaluate performance on unseen data
6. Walk-forward validation    Test robustness across changing market periods
7. Stress testing    Evaluate extreme volatility, liquidity and drawdown scenarios
8. Paper trading    Validate against live market conditions
9. Shadow deployment    Generate signals without executing orders
10. Limited capital deployment    Test with tightly controlled exposure
11. Production    Allocate capital within approved limits
12. Continuous monitoring    Detect degradation and changing market conditions
13. Suspension    Disable strategies that breach risk or performance thresholds
14. Retirement    Remove strategies whose underlying edge has disappeared
The agentic AI system can generate new hypotheses and propose modifications, but it should not autonomously promote unvalidated strategies into live trading.
12. Example of a comprehensive trading decision
Suppose the platform is evaluating a hypothetical technology stock.
Intelligence dimension    Observation    Signal
Long-term trend    Bullish    Positive
Short-term momentum    Accelerating    Positive
Relative strength    Outperforming Nasdaq    Positive
Sector rotation    Capital moving into technology    Positive
Volume    2.5x normal    Positive
Earnings revisions    Upward    Positive
Catalyst    Strong earnings guidance    Positive
Order flow    Persistent aggressive buying    Positive
Options positioning    Potentially supportive    Positive
Valuation    Historically expensive    Negative
Short interest    Elevated    Mixed
Market breadth    Narrowing    Negative
Credit conditions    Deteriorating    Negative
Volatility    Elevated    Risk
Crowding    High    Risk
A traditional trading bot might see the positive trend and generate a buy signal.

A sophisticated system would generate different decisions for different trading mandates.
Trading agent    Potential decision    Reason
Scalping agent    Conditional long    Strong immediate order flow
Day trading agent    Conditional long    Volume and momentum
Momentum agent    Watch for breakout    Strong relative performance
Swing trading agent    Wait for pullback    Elevated volatility and crowding
Position trading agent    Reduced exposure    Macro and valuation concerns
Investment agent    Wait    Insufficient valuation margin of safety
Risk agent    Limit aggregate exposure    Multiple strategies exposed to the same stock
This is how multiple agents can legitimately disagree without any of them necessarily being wrong. Their objectives and time horizons are different.
13. What I would prioritize building
Although we now have a library of 100 strategies, I would prioritize the underlying reusable capabilities.
Priority    Capability    Importance
1    Multi-timeframe market intelligence    Foundation
2    Market regime classification    Strategy selection
3    Relative strength and sector rotation    Opportunity discovery
4    Volatility and liquidity analysis    Risk and execution
5    Volume and order flow intelligence    Intraday edge
6    Earnings and catalyst intelligence    Fundamental repricing
7    Options positioning intelligence    Derivatives-driven market behavior
8    Institutional flow and crowding    Positioning risks
9    Macro and intermarket intelligence    Broader market context
10    Statistical arbitrage engine    Non-directional opportunities
11    Strategy registry and orchestration    Multi-strategy management
12    Opportunity scoring and forecasting    Capital deployment decisions
13    Portfolio construction    Aggregate risk-adjusted performance
14    Independent risk management    Capital preservation
15    Backtesting and strategy evaluation    Evidence of profitability
16    Adaptive capital allocation    Strategy-level optimization
I'm not a financial advisor, but from a platform development perspective, I would prioritize research into diversified trend following, relative strength, earnings revisions, volatility breakouts, mean reversion and market-neutral strategies before investing heavily in latency-sensitive scalping.

The latter can require expensive data and execution infrastructure to compete effectively.
Overall scope of the proposed trading platform
100
Candidate trading strategies

25
Analytical dimensions

20
Market intelligence engines

12
Fundamental alpha sources

9
Architectural planes

14
Strategy lifecycle stages


The ultimate objective should be to build an adaptive, multi-strategy, multi-timeframe, multi-factor trading platform that can identify different sources of alpha, select appropriate strategies, allocate capital dynamically and protect itself when market conditions become unfavorable.

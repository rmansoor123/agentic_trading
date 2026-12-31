# The user's strategy notes, pasted 2026-12-30

Reference, saved word for word. The thresholds and weights are starting points to test, not results.

Professional traders and money managers do not rely on a single indicator such as RSI, MACD, or moving averages to make money consistently. They build trading strategies around repeatable market behavior, statistical advantages, market regimes, catalysts, liquidity, and disciplined risk management.

Given that you are also building an agentic trading platform, I would approach this as developing a comprehensive library of trading strategies, with a market intelligence engine that determines when each strategy should be activated.

The objective should not be to predict every market movement or generate profits every day. It should be to identify opportunities where the probability and magnitude of potential profits outweigh the probability and magnitude of losses.

I'm not a financial advisor. The strategies and thresholds below are research frameworks to backtest, rather than guaranteed profitable trading rules.
1. Professional trading styles
Trading style    Holding period    Primary source of edge    Key data
Scalping    Seconds to minutes    Market microstructure    Order book, order flow, bid-ask spread
Day trading    Minutes to hours    Intraday price inefficiencies    VWAP, volume, catalysts
Momentum trading    Minutes to weeks    Continuation of price movement    Relative strength, volume, acceleration
Swing trading    2 days to several weeks    Short-term price cycles    Technical structure, catalysts
Position trading    Weeks to months    Sustained directional trends    Fundamentals, technicals, macro
Investing    Months to years    Business growth and mispricing    Valuation, earnings, cash flow
Quantitative trading    Any timeframe    Statistical inefficiencies    Historical and alternative data
Event-driven trading    Hours to months    Repricing following events    Earnings, news, corporate events
Global macro trading    Days to months    Economic and monetary cycles    Rates, currencies, commodities
Market-neutral trading    Minutes to months    Relative asset mispricing    Correlation, cointegration, factor exposure
2. How to identify a market trend
Before selecting a strategy, a professional trading system needs to determine the direction, strength, quality and maturity of a trend.
Four basic market structures. Illustrative price movements, not actual market data.
Trend detection indicators
Indicator    Bullish signal    Bearish signal
Market structure    Higher highs and higher lows    Lower highs and lower lows
20 EMA    Price above rising EMA    Price below falling EMA
50 SMA    Price above rising SMA    Price below falling SMA
200 SMA    Long-term bullish bias    Long-term bearish bias
VWAP    Price holding above VWAP    Price holding below VWAP
ADX    Above 25 suggests a strong trend    Direction determined separately
Relative strength    Outperforming benchmark    Underperforming benchmark
Volume    Expanding on upward moves    Expanding on downward moves
MACD    Positive and strengthening momentum    Negative and weakening momentum
Market breadth    Broad participation in rally    Broad participation in sell-off
Sector strength    Sector outperforming market    Sector underperforming market
Institutional flows    Evidence consistent with accumulation    Evidence consistent with distribution
No individual indicator is sufficient. Several of these indicators are correlated, so counting them as independent confirmations can create false confidence.
Multi-timeframe trend analysis
One of the most important principles in professional trading is that a stock can simultaneously be bullish on one timeframe and bearish on another.
Trading style    Primary trend timeframe    Setup timeframe    Entry timeframe
Scalper    15-minute    1–5 minute    Tick/seconds
Day trader    Daily / 1-hour    15-minute    1–5 minute
Momentum trader    Daily / 1-hour    15-minute    5-minute
Swing trader    Weekly / daily    4-hour    1-hour
Position trader    Monthly / weekly    Daily    4-hour
Investor    Monthly / quarterly    Weekly    Daily
For example, a swing trader could identify a bullish weekly trend, wait for a daily pullback and enter when the hourly trend turns bullish again.

This allows the trader to enter in the direction of the dominant trend without necessarily buying at the highest price.
3. Comprehensive library of professional trading strategies
There is no universally most profitable strategy. However, historical research provides substantial evidence for diversified trend following, momentum, value, carry and quality-based investing. 
AQR Capital Management+2


The following is a library of 40 strategies, organized by trading style.
A. Scalping strategies
These strategies depend heavily on execution speed, liquidity, transaction costs and market microstructure.
#    Strategy    Trading logic    Exit logic
1    Order book imbalance    Identify persistent imbalance between bid and ask liquidity, confirmed by executed trades    Exit when imbalance disappears
2    Order flow momentum    Detect aggressive buying or selling through executed trade volume    Exit when aggression weakens
3    Liquidity sweep reversal    Price breaks a significant level but quickly returns inside the previous range    Target previous equilibrium
4    Micro pullback    Enter a small retracement during strong intraday momentum    Previous high or low
5    Spread capture    Provide liquidity on both sides while controlling inventory    Capture spread net of costs
6    VWAP micro reversion    Trade temporary deviations from VWAP in a stable market    Return toward VWAP
7    Absorption reversal    Aggressive orders fail to move price, suggesting opposing liquidity is absorbing them    Exit at next liquidity zone
Institutional market makers have significant infrastructure advantages in this category. An independent trader should not assume that a strategy profitable before execution costs will remain profitable afterward.
B. Day trading strategies
#    Strategy    Trading logic    Exit logic
8    Opening range breakout    Trade a confirmed break of the first 5–30 minute range    Trailing stop or measured move
9    VWAP trend continuation    Buy pullbacks toward rising VWAP during bullish sessions    Previous high or trailing stop
10    VWAP reclaim    Price recovers VWAP after trading below it and establishes support    Resistance or momentum deterioration
11    Gap and go    Stock gaps following a meaningful catalyst and continues in that direction    Momentum failure
12    Gap fade    Stock gaps without sufficient justification and fails to sustain the move    Previous close or VWAP
13    Previous-day breakout    Break of previous-day high or low with volume confirmation    Next resistance or support
14    Relative strength trading    Buy stocks outperforming their sector and benchmark    Relative strength deterioration
15    Failed breakout reversal    Price breaks resistance but cannot sustain it    Opposite side of consolidation
16    Intraday range trading    Buy support and sell resistance during low-trend sessions    Opposite range boundary
17    Afternoon continuation    Morning trend consolidates and resumes later in the session    Trailing stop or market close
C. Momentum trading strategies
#    Strategy    Trading logic    Exit logic
18    Volume expansion breakout    Price breaks consolidation with unusually high relative volume    Breakout failure
19    Catalyst momentum    Trade directional repricing following material news    Catalyst exhaustion
20    Volatility contraction breakout    Volatility compresses before directional expansion    Failed breakout or trailing stop
21    52-week high breakout    Buy strong stocks breaking major historical resistance    Trend breakdown
22    Sector momentum    Identify leading sectors and their strongest constituents    Sector rotation
23    Cross-sectional momentum    Rank securities by historical risk-adjusted returns and favor leaders    Periodic rebalancing
24    Time-series momentum    Trade an asset based on its own historical return direction    Trend reversal
D. Swing trading strategies
#    Strategy    Trading logic    Exit logic
25    Trend pullback    Buy a controlled retracement within an established uptrend    Previous high or trend failure
26    Mean reversion    Buy statistically unusual weakness in an otherwise stable security    Return to historical mean
27    Breakout and retest    Wait for broken resistance to become support    Next resistance
28    Post-earnings announcement drift    Trade continuation following unexpected earnings or guidance    Repricing exhaustion
29    Oversold recovery    Enter after extreme selling begins to reverse    Mean or resistance
30    Pairs trading    Trade divergence between historically related securities    Spread normalization
E. Position trading strategies
#    Strategy    Trading logic    Exit logic
31    Long-term trend following    Hold assets with sustained positive directional trends    Long-term trend reversal
32    Earnings revision momentum    Buy companies experiencing repeated upward earnings revisions    Revision trend turns negative
33    Sector rotation    Allocate toward sectors benefiting from economic and earnings conditions    Leadership changes
34    Global macro    Position around inflation, monetary policy, growth and liquidity trends    Macro thesis invalidation
35    Fundamental turnaround    Identify improving business fundamentals before broad market recognition    Turnaround failure or full valuation
F. Institutional investing strategies
#    Strategy    Trading logic    Exit logic
36    Value investing    Buy assets trading below estimated intrinsic value    Valuation convergence
37    Quality investing    Favor high profitability, strong balance sheets and durable cash flows    Quality deterioration
38    Growth at a reasonable price    Buy sustainable growth at attractive relative valuations    Excessive valuation or slowing growth
39    Carry and volatility risk premium    Earn compensation for bearing financing, volatility or other systematic risks    Risk-adjusted opportunity disappears
40    Multi-factor investing    Combine value, quality, momentum and other systematic factors    Scheduled portfolio rebalancing
4. Detailed trading logic for key strategies
These are some of the strategies I would prioritize for research and backtesting on an independent trading platform.
Strategy 1: Trend pullback continuation
Enter after a controlled pullback shows evidence of reversal.
Underlying edge: Investors do not accumulate positions in a perfectly straight line. Established trends frequently experience temporary retracements.
Component    Example rule
Market regime    Bullish or moderately bullish
Stock trend    Price above 50 and 200 SMA
Trend strength    ADX above 25
Setup    Pullback toward 20 EMA
Volume    Declining during pullback
Confirmation    Bullish reversal with increasing volume
Entry    Break above reversal candle
Stop loss    Below recent swing low
Profit target    Previous high or trailing stop
Avoid    High-volume selling or fundamental deterioration
The key is to distinguish a temporary pullback from the beginning of a genuine downtrend.
Strategy 2: Opening range breakout (ORB)
Underlying edge: The opening period establishes an initial price discovery range. A decisive break may indicate sustained directional demand.
Component    Example rule
Universe    Liquid stocks and index ETFs
Opening range    First 15 minutes
Relative volume    Greater than 1.5 times normal
Long condition    Break above opening range high
Confirmation    Price above VWAP and strong volume
Short condition    Break below opening range low
Stop loss    Below breakout structure
Exit    2R target or trailing stop
Avoid    Repeated VWAP crossings and weak volume
Here, 2R means a profit target equal to twice the initial amount risked.
Strategy 3: Relative strength and weakness
This is particularly useful when the overall market is experiencing uncertainty.

Suppose the following happens during a trading session:
Illustrative intraday returnsStock AMarketStock B

-4%-2%0%2%4%9:3010:0010:3011:0011:3012:00













Stock A relative strength+2.8 pp

Stock B relative strength−1.8 pp



Stock A is demonstrating strength despite the market selling off. Stock B is underperforming even more than the market.

Strategy logic:
- Calculate stock return minus benchmark return.
- Calculate stock return minus sector return.
- Rank stocks by volatility-adjusted relative strength.
- Identify stocks consistently outperforming across multiple timeframes.
- Enter on a pullback or breakout confirmation.
- Exit when relative strength deteriorates.
Relative strength may indicate stock-specific demand, but price behavior alone cannot prove institutional accumulation.
Strategy 4: Mean reversion
Underlying edge: Some short-term price movements reflect temporary liquidity imbalances or emotional overreaction rather than permanent changes in value.

The statistical signal is:
\[
Z=\frac{\text{Current price}-\text{Rolling mean}}{\text{Standard deviation}}
\]

Component    Example rule
Market regime    Range-bound
Trend strength    ADX below 20
Setup    Z-score below −2
Confirmation    Selling pressure declines and price reverses
Entry    Recovery above lower statistical band
Exit    Z-score approaches zero
Stop    Further deviation or support failure
Avoid    Earnings shocks and structural downtrends
A stock being oversold does not automatically make it a buying opportunity. In a strong bear market, mean reversion can repeatedly fail.
Strategy 5: Volatility contraction breakout
Price range and volume contract before directional expansion.
Underlying edge: Periods of low volatility can precede periods of high volatility. The strategy waits for evidence of the expansion direction rather than predicting it prematurely.
Component    Example rule
Setup    Successively smaller price ranges
Volatility    Bollinger Band width below historical 20th percentile
Volume    Declining during consolidation
Trend    Prefer alignment with higher timeframe
Trigger    Break of consolidation boundary
Confirmation    Volume and volatility expansion
Stop    Inside or opposite side of consolidation
Exit    ATR-based trailing stop
Strategy 6: Post-earnings announcement drift
Underlying edge: Markets may not immediately incorporate all implications of new earnings information.

A sophisticated earnings strategy evaluates more than whether EPS beat expectations.
Signal    Bullish interpretation
EPS surprise    Earnings significantly above consensus
Revenue surprise    Revenue growth above expectations
Forward guidance    Management raises future expectations
Operating margin    Improving profitability
Free cash flow    Improving cash generation
Analyst revisions    Analysts raise forward estimates
Market reaction    Stock sustains its initial gains
Relative volume    Unusually high participation
The strategy enters after confirming that the market is sustaining the repricing, then holds until earnings revisions, momentum or the fundamental thesis deteriorates.

This can be a swing or position trading strategy.
Strategy 7: Pairs trading and statistical arbitrage
Stock AStock B

99102105108111123456789













Illustrative normalized prices showing divergence followed by convergence.
Underlying edge: Two economically related securities may temporarily diverge from their historical relationship.

The trading system:
1. Identifies economically related stocks.
2. Tests whether their price relationship is statistically stable.
3. Estimates the appropriate hedge ratio.
4. Calculates the spread and its Z-score.
5. Goes long the relatively cheap asset and short the relatively expensive asset when divergence exceeds a threshold.
6. Closes both positions when the spread normalizes.
Correlation alone is insufficient. Professional statistical arbitrage systems also evaluate cointegration, stationarity, structural breaks, borrow availability and hedge effectiveness.
Strategy 8: Long-term systematic trend following
This is one of the better-documented systematic strategy families.

Research covering more than a century of historical data found evidence of trend-following profitability across equity indices, commodities, currencies and fixed income markets. That does not guarantee future returns or establish that every moving-average strategy works. 
AQR Capital Management+1

Component    Example rule
Universe    Diversified liquid assets
Trend signals    1-month, 3-month and 12-month returns
Bullish signal    Majority of trend signals positive
Bearish signal    Majority of trend signals negative
Position sizing    Inverse volatility weighting
Rebalancing    Weekly or monthly
Risk management    Portfolio volatility targeting
Exit    Trend reversal
Primary weakness    Repeated whipsaws in sideways markets
Unlike a day trader, a systematic trend follower can tolerate numerous small losses while attempting to capture a few exceptionally large trends.
5. Market regime detection engine
This is potentially the most important component of a sophisticated trading platform.

A strategy that performs exceptionally well in a trending market may perform terribly in a range-bound market.
Market regime    Detection signals    Strategies to activate    Strategies to avoid
Strong bull trend    Rising averages, positive breadth, strong momentum    Breakout, pullback, trend following    Aggressive shorting
Weak bull trend    Positive trend but deteriorating breadth    Selective relative strength, pullbacks    Chasing extended stocks
Strong bear trend    Lower lows, negative breadth, rising volatility    Short momentum, defensive rotation    Unconfirmed dip buying
Sideways market    Low ADX, flat averages, frequent VWAP crossings    Mean reversion, pairs, range trading    Trend chasing
Volatility compression    Falling ATR, narrow price ranges    Volatility breakout setups    Premature directional entries
Volatility expansion    Rising ATR, expanding ranges    Confirmed momentum    Unhedged mean reversion
Panic/capitulation    Extreme volatility and broad selling    Confirmed reversal setups, defensive positioning    Excessive leverage
Recovery regime    Improving breadth and higher lows    Relative strength, swing momentum    Late-stage shorting
Event-driven regime    Earnings, CPI, Fed decisions, material news    Catalyst strategies    Uninformed pre-event bets
Uncertain regime    Conflicting signals    Reduced exposure or no trade    High-conviction directional bets
Example market regime classification
A basic rule-based engine could evaluate:
Signal category    Weight
Price trend and structure    25%
Market breadth    15%
Momentum    15%
Volatility    15%
Sector participation    10%
Volume and liquidity    10%
Macro conditions    10%
The output should be more sophisticated than just bullish or bearish. It should independently classify:
- Direction: bullish, bearish or neutral.
- Trend strength: weak, moderate or strong.
- Volatility: compressed, normal, elevated or extreme.
- Trend maturity: emerging, established, extended or deteriorating.
- Liquidity: healthy or stressed.
- Regime confidence: probability associated with the classification.
The weights above are illustrative starting parameters, not empirically optimized weights.
6. How to identify an emerging trend before it becomes obvious
Moving averages are lagging indicators. A professional system also needs to monitor changes in underlying market behavior.
Stage    What happens    What to monitor
1. Exhaustion    Existing trend begins losing strength    Momentum divergence, failed new lows
2. Stabilization    Price stops making meaningful new lows    Support, volatility compression
3. Relative strength    Stock starts outperforming its benchmark    Relative return, sector ranking
4. Accumulation signals    Buying pressure appears to strengthen    Volume, order flow, anchored VWAP
5. Structure change    First meaningful higher high and higher low    Break of prior swing high
6. Trend confirmation    Price establishes sustained direction    Rising averages, breadth
7. Trend acceleration    More participants enter the trend    Volume and momentum expansion
8. Trend exhaustion    Price rises but underlying strength weakens    Divergence, extreme extension
9. Distribution signals    Selling pressure begins dominating    Failed breakouts, high-volume weakness
10. Reversal    Previous trend structure breaks    Lower highs and lower lows
Illustrative trend lifecycle. Early signals offer less confirmation; late signals may offer less remaining upside.
The challenge is balancing early detection against false positives. Entering too early increases uncertainty; entering too late reduces the potential reward.
7. Institutional-grade stock scoring engine
Instead of relying on a binary buy or sell signal, your platform could score every stock across several independent dimensions.
Scoring dimension    Weight    Underlying features
Trend    20%    Market structure, moving-average slope
Relative strength    15%    Stock vs market and sector
Momentum    15%    Rate of change, acceleration
Fundamental quality    10%    Profitability, balance sheet, cash flow
Catalyst    10%    Earnings, guidance, material news
Volume and order flow    10%    Relative volume, executed trade imbalance
Market regime alignment    10%    Strategy suitability
Valuation    5%    Relative and intrinsic valuation
Execution quality    5%    Liquidity, spread, estimated slippage
Interactive stock scoring model
Adjust the individual scores to see how a weighted ranking engine works.Composite score81.8 / 100
High-ranking candidate


Trend (20%)85


Relative strength (15%)90


Momentum (15%)80


Fundamental quality (10%)70


Catalyst (10%)90


Volume and order flow (10%)75


Market regime alignment (10%)80


Valuation (5%)60


Execution quality (5%)95


Reset exampleThis is a demonstration of weighted scoring, not a calibrated probability of a profitable trade.
In production, I would have separate scoring models for each trading style. For example, valuation may have considerable weight for an investor but almost no relevance for a scalper.

I would also maintain separate outputs for opportunity quality, expected return, downside risk and execution feasibility rather than combining everything into one score.
8. What actually makes a trading strategy profitable?
A strategy does not need a 90% win rate to make money.

The fundamental concept is positive expectancy.
\[
E=(P_w\times W)-(P_l\times L)-C
\]

Where \(P_w\) is the probability of winning, \(W\) is the average profit, \(P_l\) is the probability of losing, \(L\) is the average loss and \(C\) is the average trading cost.
Trading profitability simulator
Expected profit per trade$47.50

Expected total profit$4,750.00


Win rate45%

Average winning trade$300.00

Average losing trade$150.00

Average cost per trade$5.00

Number of trades100

Break-even win rate

34.4%

Reward-to-risk ratio

2.00 : 1

Gross profit factor

1.64

Mathematical expectation under constant assumptions. Actual returns, drawdowns and trade outcomes will vary.
Notice that with the default settings, you lose 55% of your trades and still have positive expected returns.

Compare the following two traders:
Metric    Trader A    Trader B
Win rate    80%    40%
Average profit    $100    $400
Average loss    $500    $100
Expected profit per trade before costs    −$20    +$100
Expected profit over 100 trades    −$2,000    +$10,000
Trader B has a substantially better strategy despite being wrong more frequently.
9. Risk management strategies used by professional traders
The risk management engine should operate independently from the signal generation engine.
Risk control    Logic
Position sizing    Size positions based on predefined capital at risk
Volatility adjustment    Reduce position size when volatility increases
Stop loss    Exit when the trade thesis becomes invalid
Trailing stop    Protect gains while allowing trends to continue
Maximum daily loss    Disable new trades after reaching a daily loss limit
Maximum drawdown    Reduce or suspend exposure after portfolio deterioration
Correlation management    Prevent excessive exposure to related stocks
Sector concentration    Limit exposure to individual industries
Event risk    Manage exposure around earnings and macro announcements
Liquidity risk    Prevent positions that cannot be exited efficiently
Regime risk    Disable strategies unsuitable for current conditions
Execution risk    Reject trades with excessive spread or slippage
Leverage management    Limit borrowing and gross exposure
Strategy degradation    Suspend strategies when live performance diverges materially from expectations
Kill switch    Stop automated trading during system or market anomalies
Position sizing example:
\[
\text{Shares}=\frac{\text{Capital at risk}}{\text{Entry price}-\text{Stop price}}
\]

For a hypothetical $100,000 account:
Parameter    Value
Capital risk per trade    0.5%
Dollar risk    $500
Entry price    $100
Stop price    $98
Risk per share    $2
Position size    250 shares
Position value    $25,000
A stop loss does not guarantee that the loss will be limited to $500. Gaps, liquidity conditions and slippage can produce larger losses.
10. Which strategies have the strongest evidence?
I would distinguish historical empirical evidence from popularity among traders.
Strategy family    Historical evidence    Independent trader feasibility
Diversified trend following    Strong    High
Cross-sectional momentum    Strong    High
Value investing    Strong    High
Quality investing    Strong    High
Multi-factor investing    Strong    High
Earnings revision momentum    Substantial    High
Post-earnings drift    Substantial, implementation dependent    High
Carry strategies    Strong, with material tail risks    Medium
Statistical arbitrage    Implementation dependent    Medium
Short-term mean reversion    Market and cost dependent    Medium
Opening range breakout    Parameter and market dependent    High
VWAP continuation    Implementation dependent    High
Order flow scalping    Execution dependent    Low–medium
Market making    Infrastructure dependent    Low
High-frequency arbitrage    Infrastructure dependent    Very low
These are qualitative research assessments, not rankings of realized profitability.

It is particularly important not to underestimate the difficulty of day trading. A published study of Taiwanese day traders from 1992–2006 found that less than 1% demonstrated reliable positive abnormal returns after fees. This is not a universal success-rate estimate, but it illustrates the difficulty of achieving a persistent short-term edge. 
ScienceDirect+1

11. Architecture for your agentic trading platform
Given your work on building an agentic trading system, I would design it as a multi-strategy trading platform rather than a single AI trading bot.
Market Data & Intelligence Plane
Prices · Order book · News · Fundamentals · Macro
Market Regime Detection Engine
Trend · Volatility · Breadth · Liquidity · Events
Strategy Orchestration Plane
Scalping agent


Day trading agent


Momentum agent


Swing agent


Position agent


Investment agent




Signal Aggregation & Ranking Engine
Expected return · Confidence · Time horizon · Conflicts
Portfolio Construction & Risk Engine
Position sizing · Exposure · Correlation · Drawdown
Execution Management Engine
Order routing · Slippage · Fill quality · Broker integration
Performance & Learning Engine
Attribution · Backtesting · Drift detection · Strategy evaluation
Feedback into strategy research and validation

Each trading agent should have a clearly defined strategy mandate, supported market regimes, required features, entry and exit rules, risk limits and performance expectations.

LLMs can help analyze news, interpret earnings, generate research hypotheses and explain trading decisions. Deterministic or validated quantitative models should control order execution, position sizing and hard risk limits.
12. Strategy evaluation and backtesting
Before any strategy is permitted to trade real capital, the platform should evaluate it against the following metrics.
Metric    Purpose
CAGR    Annualized return
Sharpe ratio    Return relative to total volatility
Sortino ratio    Return relative to downside volatility
Calmar ratio    Return relative to maximum drawdown
Maximum drawdown    Worst historical peak-to-trough loss
Profit factor    Gross profits divided by gross losses
Expectancy    Average expected net profit per trade
Win rate    Percentage of profitable trades
Payoff ratio    Average win relative to average loss
Alpha    Return beyond benchmark or factor exposure
Beta    Sensitivity to market movements
Turnover    Frequency of portfolio changes
Slippage    Difference between expected and actual execution
Capacity    Capital that can be deployed without degrading returns
Regime performance    Performance under different market conditions
Time underwater    Time required to recover from drawdowns
Tail risk    Exposure to extreme adverse outcomes
Out-of-sample performance    Performance on unseen historical data
Live degradation    Difference between backtested and actual results
The backtesting engine must account for survivorship bias, look-ahead bias, overfitting, transaction costs, corporate actions, short borrowing costs and realistic execution assumptions.
13. Recommended strategy development sequence
For your platform, I would prioritize the following research sequence, rather than attempting to implement all 40 strategies simultaneously.
Phase    Strategies and capabilities    Objective
1    Multi-timeframe trend detection    Establish market intelligence
2    Relative strength and sector ranking    Identify leading and lagging assets
3    Trend pullback and breakout    Capture directional opportunities
4    VWAP and opening range strategies    Add intraday trading
5    Mean reversion and range trading    Handle non-trending markets
6    Earnings and catalyst strategies    Capture fundamental repricing
7    Volatility contraction and expansion    Detect emerging opportunities
8    Pairs trading and statistical arbitrage    Add market-neutral opportunities
9    Fundamental and multi-factor investing    Support longer-term capital allocation
10    Portfolio-level strategy allocation    Allocate capital across validated strategies
11    Order flow and microstructure    Add sophisticated short-term execution
12    Adaptive strategy selection    Detect and respond to strategy degradation
Research worth studying
These papers provide a stronger foundation than most social media trading tutorials.
- A Century of Evidence on Trend-Following Investing — long-term systematic trend following.
- Investing with Style — institutional factor investing.
- How Do Factor Premia Vary Over Time? — factor performance and overfitting.
- The Cross-Section of Speculator Skill — empirical research on day-trading profitability.
The most important principle: Rather than building an AI system that attempts to predict whether a stock will go up or down tomorrow, build a system that answers:
- What market regime are we currently in?
- Which stocks are demonstrating genuine strength or weakness?
- Which trading strategies have historically performed well under comparable conditions?
- What is the expected reward relative to the risk?
- How much capital should be allocated?
- What would invalidate the trade?
- Is there sufficient evidence to trade at all?
Sometimes the most profitable decision is not to trade.

Since you have also been exploring trading as a source of income, I would avoid imposing a mandatory daily profit target on the platform. That can encourage it to manufacture opportunities when none exist. Optimize for long-term risk-adjusted returns and capital preservation instead.

The 40 strategies and example parameters above constitute a proposed research library. I have not backtested them or audited your existing trading repository as part of this answer, so they should not be treated as validated production strategies.

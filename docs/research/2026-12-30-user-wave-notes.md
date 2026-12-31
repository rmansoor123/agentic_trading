# Wave notes from the user, 2026-12-30, word for word

1. What exactly is a wave?
I would propose the following definition:

A wave is a sustained directional repricing of an asset over a measurable period, producing a statistically significant return relative to its normal behavior, market benchmark and comparable assets.

A wave may be driven by fundamental changes, capital flows, market sentiment, macroeconomic developments, positioning imbalances or temporary supply-demand dynamics.

A wave has several characteristics:
- Direction — bullish or bearish.
- Magnitude — how much price appreciates or depreciates.
- Duration — how long the movement persists.
- Velocity — how quickly returns accumulate.
- Acceleration — whether the movement is strengthening.
- Efficiency — how consistently price moves in the intended direction.
- Persistence — how likely the movement is to continue.
- Origin — what caused the repricing.
- Maturity — how far the wave has progressed.
- Remaining opportunity — how much potential return remains relative to risk.
This is our proposed product definition, rather than an established industry-standard definition of a wave.
2. Classification of waves by time horizon
I would define seven primary wave categories.
Wave category    Duration    Illustrative absolute return    Primary persona
Micro wave    Seconds–15 minutes    0.1–1%    Scalper
Intraday wave    15 minutes–1 trading day    0.5–5%    Day trader
Short-term wave    2–10 trading days    3–15%    Momentum trader
Swing wave    10–20 trading days    5–25%    Swing trader
Medium-term wave    20–60 trading days    10–50%    Wave trader
Long-term wave    60–250 trading days    20–100%    Position trader
Structural wave    1–5 years or longer    50–500%+    Investor
These return ranges are illustrative starting points, not mandatory thresholds or expected returns. The system should dynamically adjust its definition according to the asset's volatility, market capitalization, liquidity and historical behavior.

For example, a 10% monthly appreciation in a defensive utility company could be more significant than a 20% monthly appreciation in a speculative biotechnology company.
Waves can exist within other waves
Structural direction
Price movement
Intermediate waves

Illustrative multi-timeframe wave structure, not an actual stock chart.
A stock could simultaneously be experiencing:
- A three-year structural bullish wave.
- A six-month fundamental repricing wave.
- A two-month momentum wave.
- A five-day bearish correction wave.
- A bullish intraday recovery wave.
All five observations could be correct simultaneously.

The platform should therefore maintain a multi-timeframe wave map for every security.
3. Difference between a trend, momentum, breakout and wave
These concepts are related but not identical.
Concept    Question it answers
Trend    In which direction is the asset moving?
Momentum    How rapidly is the asset moving?
Acceleration    Is momentum increasing or decreasing?
Breakout    Has price escaped an established range?
Volatility    How large are the price fluctuations?
Wave    Is the asset experiencing a meaningful and sustained repricing episode?
Wave maturity    How far has the repricing progressed?
Wave potential    How much attractive opportunity may remain?
Ordinary bullish trend
Steady appreciation without exceptional repricing.

Bullish expansion wave
Accelerating and unusually large appreciation.

Temporary price spike
Large movement without sustained follow-through.

Bearish repricing wave
Sustained deterioration in market valuation.


The objective is not simply to find stocks that are trending upward. It is to identify unusually attractive repricing episodes.
4. The mathematical dimensions of a wave
I would establish the following 20 measurable dimensions.
#    Dimension    Quantitative measurement
1    Direction    Sign of cumulative return
2    Magnitude    Percentage price change
3    Duration    Time between estimated wave origin and termination
4    Velocity    Return per unit of time
5    Acceleration    Change in return velocity
6    Relative performance    Return minus benchmark return
7    Sector outperformance    Return minus sector return
8    Statistical significance    Return percentile or standardized abnormal return
9    Volatility-adjusted magnitude    Return divided by expected horizon volatility
10    Directional efficiency    Net price movement divided by total price movement
11    Persistence    Frequency and consistency of directional returns
12    Maximum favorable excursion    Largest favorable price movement
13    Maximum adverse excursion    Largest unfavorable price movement
14    Internal drawdown    Largest peak-to-trough decline within the wave
15    Volume participation    Relative volume and directional volume
16    Liquidity quality    Spread, depth and market impact
17    Fundamental support    Earnings and business expectation changes
18    Catalyst strength    Estimated materiality of new information
19    Market participation    Breadth of related stocks participating
20    Remaining potential    Conditional forecast of future upside and downside
Example: Directional efficiency
Two stocks can generate identical returns while presenting very different trading opportunities.
Stock A
+30%
Relatively efficient directional movement.

Stock B
+30%
Highly volatile and inefficient movement.


Directional efficiency can be calculated as:
\[
E=\frac{|P_t-P_0|}{\sum_{i=1}^{t}|P_i-P_{i-1}|}
\]

The result ranges from zero to one. Values closer to one indicate more direct price movement.

The wave engine should consider this when ranking opportunities, rather than simply maximizing potential returns.
5. Define waves relative to normal stock behavior
This is one of the most important requirements.

Instead of using only fixed return thresholds, the system should calculate an abnormal return score.

A simplified version is:
\[
Z_{\text{wave}}=
\frac{R_{\text{actual}}-R_{\text{expected}}}
{\sigma_{\text{horizon}}}
\]

Where expected return can be estimated using a market or multi-factor model, and volatility is measured over the corresponding horizon.
Wave significance calculator
Actual return25%

Expected return3%

Expected horizon volatility8%

Abnormal return+22%

Standardized wave magnitude2.75σ


Strong abnormal movement
Illustrative standardized score. Actual stock returns have fat tails and are not necessarily normally distributed.
In production, I would also use empirical historical return percentiles and factor-adjusted residual returns.

This allows the platform to discover waves across large-cap, mid-cap and small-cap stocks without automatically favoring the most volatile companies.
6. Comprehensive classification of wave types
I would classify waves according to their underlying source, rather than simply their duration.
Wave family    Wave subtypes    Primary driving force
Fundamental    Growth acceleration, profitability, turnaround    Business performance
Earnings    Earnings surprise, guidance, revisions, earnings drift    Changing expectations
Valuation    Multiple expansion, compression, value recovery    Market valuation
Technical    Breakout, reversal, continuation, consolidation    Price structure
Momentum    Acceleration, continuation, exhaustion    Directional persistence
Volatility    Compression breakout, expansion, normalization    Changing uncertainty
Liquidity    Liquidity expansion, vacuum, forced selling    Market depth and demand
Institutional    Accumulation, distribution, rebalancing    Capital flows
Positioning    Short squeeze, crowded-long unwind, gamma squeeze    Forced or hedging flows
Sector    Sector rotation, industry leadership, catch-up    Sector-level demand
Narrative    AI, cybersecurity, robotics, emerging technology    Investment themes
Macro    Rate sensitivity, inflation, economic recovery    Economic repricing
Policy    Government spending, tariffs, regulation    Policy changes
Commodity    Supply shock, commodity cycle    Commodity fundamentals
Behavioral    Panic, euphoria, overreaction, underreaction    Investor psychology
Corporate event    Acquisition, spin-off, restructuring    Corporate developments
Statistical    Mean reversion, residual momentum, lead-lag    Quantitative anomalies
Structural    Technological transformation, secular growth    Long-term economic change
Each wave can have multiple contributing drivers.

For example, a PANW-like wave could be classified as:
- Primary driver: earnings and fundamental repricing.
- Secondary driver: cybersecurity sector rotation.
- Tertiary driver: AI security narrative.
- Confirmation mechanism: momentum and volume expansion.
- Risk mechanism: valuation expansion and crowding.
These are illustrative classifications, not a verified attribution of PANW's recent returns.
7. Wave lifecycle intelligence
I would define a more comprehensive lifecycle consisting of 12 stages.
Conceptual bullish wave lifecycle. Actual wave boundaries are uncertain in real time.
Stage    Name    What the system detects
1    Dormancy    No meaningful directional opportunity
2    Preconditioning    Conditions becoming favorable
3    Formation    Early evidence of repricing
4    Ignition    Catalyst or structural change
5    Confirmation    Multiple signals validate the developing wave
6    Expansion    Sustained directional movement
7    Acceleration    Increasing velocity and participation
8    Consolidation    Temporary pause within the wave
9    Maturity    Established movement with increasing extension
10    Exhaustion    Declining momentum or deteriorating participation
11    Termination    Original wave thesis becomes invalid
12    Unwind    Reversal or normalization
The system must allow stages to repeat, be skipped or reverse. A consolidation could lead to another expansion phase rather than termination.
8. The most important capability: finding waves before they form
I would build four separate opportunity discovery engines.
Engine    Question answered
Pre-wave discovery    Which stocks are developing conditions favorable to a future wave?
Emerging wave discovery    Which stocks are beginning a statistically meaningful repricing?
Active wave discovery    Which existing waves have attractive remaining potential?
Next-wave discovery    Which stocks could begin a new wave after consolidation or correction?
The last capability is particularly important.

A stock that has already appreciated 30% could subsequently consolidate for two weeks and begin another 20% wave.

The platform should not permanently discard a stock simply because it has already experienced a substantial rally.
Leading, coincident and lagging indicators
Indicator    Classification    Purpose
Upward earnings revisions    Potentially leading    Detect changing expectations
Improving sector leadership    Potentially leading    Identify emerging capital rotation
Relative strength improvement    Leading/coincident    Identify emerging leadership
Volatility compression    Potentially leading    Detect conditions for expansion
Improving fundamental performance    Leading/coincident    Identify business repricing
New material catalyst    Leading/coincident    Detect wave ignition
Abnormal options activity    Potentially leading    Identify changing positioning
Volume expansion    Coincident    Confirm participation
Breakout    Coincident    Confirm price structure change
Moving average crossover    Generally lagging    Confirm established direction
Extreme historical returns    Lagging    Identify existing waves and extension
No individual indicator should be assumed to predict waves reliably without validation.
9. Wave detection algorithms
I would not rely on a single algorithm. The platform should implement multiple complementary detection methodologies.
Algorithm    Purpose
Multi-horizon return analysis    Detect unusually large returns across timeframes
Rolling percentile analysis    Compare current movement with historical behavior
ATR-based directional change    Identify volatility-adjusted turning points
ZigZag segmentation    Identify historical price movement episodes
Change-point detection    Identify changes in return, volatility or volume behavior
CUSUM filters    Detect statistically meaningful cumulative changes
Bayesian change-point detection    Estimate probability of a new market state
Hidden Markov models    Classify latent wave states
Kalman filters    Estimate evolving underlying trend
Wavelet decomposition    Separate movements at different time scales
Factor residual analysis    Identify stock-specific abnormal returns
Cross-sectional ranking    Identify emerging market leaders
Relative strength acceleration    Detect improving outperformance
Clustering    Discover recurring historical wave archetypes
Triple-barrier labeling    Define successful and failed opportunities
Survival analysis    Estimate wave duration and termination risk
Quantile regression    Estimate potential return distributions
Gradient boosting    Predict wave formation and continuation
Learning-to-rank    Rank prospective wave opportunities
Ensemble modeling    Combine independently validated detectors
A critical distinction is that some algorithms, such as ZigZag segmentation, can use future price information to confirm historical turning points. They are useful for historical labeling but must not introduce look-ahead bias into live detection or backtesting.
10. Wave scoring framework
Instead of assigning one universal wave score, I would define 12 separate scores.
Score    What it measures
Wave formation score    Evidence that a wave is developing
Wave significance score    Statistical abnormality of movement
Wave quality score    Persistence and directional efficiency
Wave strength score    Magnitude and participation
Wave acceleration score    Rate of momentum improvement
Wave maturity score    Estimated lifecycle progression
Wave continuation score    Evidence supporting further movement
Wave exhaustion score    Evidence that the movement is weakening
Wave reversal score    Evidence of directional change
Wave remaining potential score    Estimated future reward
Wave risk score    Downside, volatility and execution risks
Wave confidence score    Reliability and agreement of available evidence
These scores should remain separate because a strong wave is not necessarily an attractive new trading opportunity.
Comparison of three hypothetical waves
Stock A — Emerging wave
Formation

75

Strength

55

Maturity

20

Remaining potential

85

Risk

30


Stock B — Mature wave
Formation

95

Strength

90

Maturity

75

Remaining potential

50

Risk

60


Stock C — Exhausting wave
Formation

90

Strength

95

Maturity

95

Remaining potential

15

Risk

90


Illustrative scores, not live market forecasts.
Stock C has the strongest existing wave but the weakest remaining opportunity.

Stock A has a less established wave but potentially greater remaining upside.

This is precisely the distinction I would want your system to make.
11. Multi-timeframe wave intelligence for every trader persona
The wave engine should be shared infrastructure, not restricted to a dedicated wave trader.
Trader persona    Primary wave    Supporting wave    Entry timeframe
Scalper    Micro wave    Intraday wave    Tick–1 minute
Day trader    Intraday wave    Short-term wave    1–5 minutes
Momentum trader    Short-term wave    Medium-term wave    5–60 minutes
Swing trader    Swing wave    Medium-term wave    1–4 hours
Wave trader    Medium-term wave    Long-term wave    4 hours–daily
Position trader    Long-term wave    Structural wave    Daily–weekly
Investor    Structural wave    Long-term wave    Weekly–monthly
For each stock, the platform should generate a wave alignment matrix.
Multi-timeframe wave profile
Hypothetical stock XYZMicro
Acceleration
Bullish


Intraday
Expansion
Bullish


Short-term
Correction
Bearish


Swing
Consolidation
Neutral


Medium-term
Expansion
Bullish


Long-term
Confirmed
Bullish


Structural
Emerging
Bullish



In this example, a short-term correction exists within a larger bullish wave. That could represent a potential pullback opportunity for a medium-term trader while simultaneously presenting a bearish opportunity for a shorter-term trader.
12. Wave intelligence beyond individual stocks
The platform should detect waves at multiple levels of the financial ecosystem.
Wave level    Examples
Global market wave    Global equity recovery
Asset class wave    Equities, bonds, commodities, gold
Country wave    US, Japan, emerging markets
Index wave    S&P 500, Nasdaq, Russell 2000
Sector wave    Technology, energy, financials
Industry wave    Cybersecurity, semiconductors
Subindustry wave    AI security, data center networking
Thematic wave    Robotics, nuclear energy, rare earths
Factor wave    Value, growth, quality, momentum
Individual stock wave    PANW or another company
Derivatives wave    Implied volatility or positioning
Capital flow wave    Institutional rotation between asset classes
Wave propagation intelligence
Macroeconomic or technological change
New source of demand or changing expectations
Asset class and thematic waves
Sector A

Sector B

Sector C


Industry and supply chain waves
Wave leaders


Emerging participants


Catch-up candidates



Persona-specific trading leads
Entry timing, expected return, risk and remaining potential

This could help the system discover opportunities in related stocks before their movements become obvious, provided the economic relationships are genuine and historically validated.
13. AI should discover wave patterns itself
I would not want you or the coding agent to manually define every possible wave pattern.

The system should support an automated research loop.
Research stage    AI responsibility
Historical discovery    Identify millions of candidate price movement episodes
Feature extraction    Capture conditions before, during and after each wave
Pattern discovery    Identify recurring combinations of characteristics
Clustering    Discover distinct wave archetypes
Hypothesis generation    Propose explanations for recurring patterns
Feature discovery    Identify potentially predictive variables
Model development    Train formation, continuation and exhaustion models
Backtesting    Evaluate historical economic value
Falsification    Attempt to disprove discovered relationships
Validation    Test against unseen periods and assets
Live observation    Generate shadow-mode leads
Learning    Monitor outcomes and propose improvements
For example, the AI might discover a hypothetical pattern such as:
Stocks experiencing multiple upward earnings revisions, improving sector-relative strength, decreasing volatility and expanding volume following a breakout have historically exhibited a higher frequency of strong 40-day repricing episodes.

The platform would then test that hypothesis against all eligible historical observations, including unsuccessful setups.

It should not assume that a pattern is valid simply because an LLM can explain it convincingly.
14. Forecast wave potential as a distribution
The system should not simply predict that a stock will appreciate 30%.

It should forecast a range of possible outcomes.
40-day wave return forecast
Hypothetical probability distribution0%7%14%21%28%Below −20%−20 to −10%−10 to 0%0 to 10%10 to 20%20 to 30%30 to 40%Above 40%













Probability of gain75%

Probability of 20%+ gain31%

Probability of 10%+ loss12%


Illustrative distribution, not a trained model's forecast.
The system should generate forecasts for multiple horizons, including:
Forecast horizon    Outputs
Next 5 minutes    Micro-wave continuation and reversal
Next 30 minutes    Intraday opportunity
Next trading day    Short-term directional movement
Next 5 days    Momentum wave
Next 10 days    Swing opportunity
Next 20 days    Monthly repricing
Next 40 days    Medium-term wave
Next 60 days    Extended wave
Next 120 days    Position opportunity
Next 250 days    Long-term opportunity
Next 1–5 years    Structural opportunity scenarios
15. Comprehensive Wave Intelligence architecture
I would now establish a dedicated architectural plane with the following layers.
Layer    Components
1. Wave definition    Configurable taxonomy, duration, magnitude and significance
2. Wave data    Historical prices, fundamentals, events, options and macro data
3. Historical wave mining    Episode extraction, segmentation and labeling
4. Wave feature engineering    Pre-wave, active-wave and post-wave characteristics
5. Multi-timeframe detection    Micro through structural wave detectors
6. Wave classification    Type, origin, direction and archetype
7. Wave lifecycle    Formation, ignition, expansion, maturity and termination
8. Wave forecasting    Magnitude, probability, duration and return distributions
9. Wave propagation    Sector, theme, supply chain and cross-asset relationships
10. Wave quality assessment    Efficiency, persistence and participation
11. Wave opportunity assessment    Remaining upside, downside and expected economic value
12. Wave risk intelligence    Crowding, extension, failure and liquidity
13. Persona mapping    Match waves to trader objectives
14. Lead generation    Ranked and explainable opportunities
15. Wave monitoring    Continuation, invalidation and exhaustion alerts
16. Wave portfolio management    Exposure, correlation and capital allocation
17. Wave evaluation    Precision, recall, capture ratio and net returns
18. Automated wave research    Pattern discovery, hypothesis testing and model improvement
16. Wave intelligence should answer 10 fundamental questions
For every stock, at every relevant timeframe, the system should answer:
Question    Expected system output
Is a wave forming?    Formation score
What type of wave is it?    Wave classification
Why is it forming?    Evidence-backed causal hypotheses
When did it begin?    Estimated origin and uncertainty
How significant is it?    Statistical significance
What stage is it in?    Lifecycle classification
How long could it last?    Duration forecast
How large could it become?    Return distribution
How much opportunity remains?    Remaining potential and risk
Which trader should consider it?    Persona-specific lead
17. Proposed implementation sequence
Phase    Requirements    Priority
1    Wave taxonomy and mathematical definitions    P0
2    Historical wave extraction and labeling    P0
3    Multi-timeframe wave detection    P0
4    Wave lifecycle classification    P0
5    Wave quality and significance scoring    P0
6    Persona-specific opportunity generation    P0
7    Fundamental and catalyst-driven wave detection    P1
8    Sector and thematic wave detection    P1
9    Wave propagation intelligence    P1
10    Probabilistic wave forecasting    P1
11    Remaining opportunity and exhaustion detection    P1
12    Automated historical pattern discovery    P2
13    Adaptive wave portfolio construction    P2
14    Continuous wave research and learning    P2
18. My proposed overall trading intelligence framework
I would now organize your platform around eight fundamental questions.
1

Market intelligence
What is happening?

2

Trend intelligence
In which direction is the market moving?

3

Wave intelligence
Where are significant repricing episodes developing?

4

Opportunity intelligence
Where is attractive remaining economic value?

5

Strategy intelligence
How can each trader persona exploit the opportunity?

6

Portfolio intelligence
How should capital be allocated?

7

Risk intelligence
What could go wrong?

8

Learning intelligence
What worked, what failed and what can be improved?


I would make Wave Intelligence a core intellectual property component of your platform.

The real differentiation would not be identifying stocks that have already returned 30–50%. Many existing screeners can do that.

The differentiation would be identifying:
- Stocks that are preparing for their next major wave.
- Stocks beginning a wave before it becomes widely recognized.
- Stocks participating in larger sector or structural waves.
- Stocks undergoing temporary corrections within larger bullish waves.
- Stocks whose existing waves still have substantial remaining potential.
- Stocks whose waves are approaching exhaustion.

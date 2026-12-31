"""Every strategy in the user's two sets of notes (1 to 100) and three added here (101 to 103): when it fits, how it enters, how it leaves, why it could work, and where it stands.
Entry ideas are the user's. Exits of 41 to 100 were not in the notes and are ours. Results: docs/research/code/library_round1.py unless the note says otherwise."""
from __future__ import annotations

FAMILIES = [("Scalping", 1, 7), ("Day trading", 8, 17), ("Momentum", 18, 24), ("Swing trading", 25, 30), ("Position trading", 31, 35), ("Investing", 36, 40), ("Liquidity and order book", 41, 50), ("Options and volatility", 51, 60),
            ("Big-money flows", 61, 70), ("Behaviour and sentiment", 71, 80), ("Economy and other markets", 81, 90), ("Events and quantitative", 91, 100), ("Added by Claude", 101, 103)]
WHEN = {"any": "Any market", "up": "Rising market", "down": "Falling market", "side": "Sideways market", "quiet": "Quiet market", "wild": "Wild market"}

# n | name | persona | status | when | entry | exit, or wrong if | why it could work | where it stands
_ROWS = """
1|Order book imbalance|scalper|missing|any|Many more waiting buyers than sellers, confirmed by trades|The imbalance disappears|Liquidity|Needs the order book.
2|Order flow momentum|scalper|missing|any|Aggressive buying or selling keeps growing|The aggression weakens|Liquidity|Needs trade-by-trade history.
3|Liquidity sweep reversal|scalper|missing|side|Price breaks a clear level and returns inside at once|Reaches the middle of the old range, or breaks again|Liquidity|Needs the order book.
4|Micro pullback|scalper|to_test|up|A small dip while the day's move is strong|The day's previous high or low|Persistence|Only on the 46 stocks with one-minute history.
5|Spread capture|scalper|missing|quiet|Quote on both sides and control the inventory|Inventory grows on one side|Liquidity|Needs exchange-speed systems.
6|VWAP micro reversion|scalper|no_edge|side|Price stretches away from the day's average price|Back at the average price|Mean reversion|Our VWAP trades fell short on 46 stocks (best t 1.9).
7|Absorption reversal|scalper|missing|side|Heavy selling stops pushing the price down|The next level, or selling breaks through|Liquidity|Needs the order book.
8|Opening range breakout|day|no_edge|wild|Break of the first 15 minutes' high or low, on volume 1.5 times normal and the right side of VWAP|Twice the risk, or back inside the range|Persistence|Failed on 46 fixed stocks. Worth a retest on stocks in the news, once we have their one-minute history.
9|VWAP trend continuation|day|no_edge|up|A dip to a rising VWAP|The day's high, or a close below VWAP|Persistence|VWAP trades fell short on 46 stocks (best t 1.9).
10|VWAP reclaim|day|no_edge|any|Price climbs back over VWAP and holds|Resistance, or VWAP is lost again|Behaviour|VWAP trades fell short on 46 stocks (best t 1.9).
11|Gap and go|day|no_edge|up|A gap on real news keeps going|Momentum fails|Information|Following gaps failed on 46 stocks.
12|Gap fade|day|partial|side|A gap without a good reason stalls|Yesterday's close or VWAP|Behaviour|Fading gaps above 4% looked better (t 1.7), but was not the version chosen in advance.
13|Previous-day breakout|day|to_test|any|Break of yesterday's high or low on volume|The next level, or back inside|Persistence|Only on the 46 stocks with one-minute history.
14|Relative strength trading|day|no_edge|any|Buy what beats its sector and the market, short what lags|The strength fades|Persistence|The 10:00 version stopped working after 2024. Over weeks: shorting weak stocks in a strong market looked good since 2014 and lost money in 2003 to 2013.
15|Failed breakout reversal|day|to_test|side|Price breaks a level and falls back|The other side of the range|Behaviour|Only on the 46 stocks with one-minute history.
16|Intraday range trading|day|to_test|side|Buy the bottom of the day's range, sell the top|The other edge, or a break|Mean reversion|Only on the 46 stocks with one-minute history.
17|Afternoon continuation|day|no_edge|up|The morning's move rests, then resumes|The close|Persistence|The first half hour did not predict the last.
18|Volume expansion breakout|momentum|no_edge|up|Break out of a base on unusual volume|The breakout fails|Persistence|57,000 breakouts since 2014 did slightly worse than the average stock.
19|Catalyst momentum|momentum|no_edge|any|Go with the move after material news|The news is absorbed|Information|Trending stocks with solid news showed no edge. The news trades on the Morning plan keep their own record.
20|Volatility contraction breakout|momentum|no_edge|quiet|Bands in their tightest fifth, then a 20-day high (or low) on volume 1.5 times normal|A close back through the 20-day average, or 20 days|Volatility|12,484 buys gained 0.5% each, level with the average stock. Shorts lost money.
21|52-week high breakout|momentum|no_edge|up|A strong stock passes its yearly high|The trend breaks|Behaviour|No pass at any holding time (best t 1.4).
22|Sector momentum|momentum|on_trial|up|Top fifth of industries over six months, and inside them the top fifth of stocks|After a month, unless it qualifies again|Persistence|Our Sector leaders. +2.3% a month since 2014, 1.1 points ahead of the average stock. In 2003 to 2013 only 0.2 ahead.
23|Cross-sectional momentum|momentum|no_edge|up|Own the best 12-month performers|Monthly re-ranking|Persistence|Did not pass (best t 1.5).
24|Time-series momentum|momentum|partial|any|Hold what is above where it was 1, 3 and 12 months ago|Most of the three turn|Persistence|On eight funds since 2005: 5.5% a year against 7.1% for holding them, with a worst fall of 9% against 35%.
25|Trend pullback|swing|on_trial|up|A dip in a strong uptrend turns up|21 days in our version|Persistence|Our Leader dip. Your exact rules (ADX, 20-day average, volume, stop, twice the risk): 26,891 buys gained 0.3% each, level with the average stock.
26|Mean reversion|swing|no_edge|side|Two deviations under the 20-day average with ADX under 20, then an up day|10 days, or an earnings report|Mean reversion|23,632 buys gained 0.8% in 10 days, but only 0.06 more than the average stock. Shorts lost money.
27|Breakout and retest|swing|no_edge|up|Breaks a 50-day high, returns to it and holds|5% under the level, or 20 days|Behaviour|48,248 buys, level with the average stock.
28|Post-earnings drift|event|partial|any|A surprise and a 5% move on double volume, still held three days later|42 days|Information|Shorting misses passes at 2 and 5 days in our lab. With follow-through over 42 days there was no edge.
29|Oversold recovery|swing|no_edge|side|An extreme fall starts to turn|The 20-day average|Mean reversion|RSI and similar indicators: 0 of 108 tests passed.
30|Pairs trading|neutral|next|side|Two linked stocks drift two deviations apart|The gap closes, or the link breaks|Relative mispricing|32,000 cases on industry funds averaged zero. Next: pairs of single stocks.
31|Long-term trend following|position|partial|up|Hold what is above its long average|The long trend turns|Persistence|Calmer returns, not higher ones, on eight funds since 2005.
32|Earnings revision momentum|position|missing|any|Analysts keep raising their estimates|The raises stop|Information|Needs the history of analyst estimates.
33|Sector rotation|position|partial|up|Hold the sectors leading over six months|Leadership changes|Persistence|Industry leadership lasts in 4 to 5 of 5 periods, below our bar.
34|Global macro|macro|missing|any|A view on rates, inflation and growth|The view is proven wrong|Macro repricing|Needs futures prices.
35|Fundamental turnaround|position|no_edge|any|Yearly operating profit turns positive, price over its 200-day average|63 days|Fundamental change|497 buys gained 4.6% each, 1.2 points ahead, but in only 38% of years.
36|Value investing|investor|no_edge|any|Top fifth on cash flow against price|63 days, then re-rank|Risk premium|11,915 buys gained 3.4% each, 0.3 points ahead. Better since 2021 (0.9).
37|Quality investing|investor|no_edge|any|High gross profit on assets, with a rising price|A month, then re-rank|Risk premium|12,465 buys, 0.2 points ahead of the average stock (t 0.2).
38|Growth at a reasonable price|investor|no_edge|any|Sales up 15% or more, profit up, price under the middle of the market|63 days, then re-rank|Fundamental change|Behind the average stock to 2020, ahead since. Not steady.
39|Carry and volatility premium|macro|missing|quiet|Collect the premium for bearing risk|The calm ends|Risk premium|Options history only starts on December 22, 2026.
40|Multi-factor investing|neutral|on_trial|any|Many signals ranked together, best against worst|The rank fades|Risk premium|Our Daily Book. A plainer mix of nine classic signals came to zero over 24 years, so the choice of signals matters.
41|Liquidity vacuum|scalper|missing|wild|Little waiting in the order book ahead of the price|The book fills again|Liquidity|Needs the order book.
42|Volume profile breakout|swing|to_test|up|Leaves the price zone where most trading happened|Back inside the zone|Liquidity|Daily volume gives a rough version.
43|Point of control reversion|swing|to_test|side|Far from the most-traded price|Back at that price|Mean reversion|Daily volume gives a rough version.
44|Anchored VWAP|swing|no_edge|any|Crosses back over the average price paid since the last earnings|21 days, or crosses back|Behaviour|19,359 buys and 27,684 shorts, both level with the average stock.
45|Cumulative delta divergence|day|missing|any|Price and aggressive orders disagree|They agree again|Liquidity|Needs trade-by-trade history.
46|Iceberg order detection|scalper|missing|any|The same price keeps refilling|The refilling stops|Liquidity|Needs the order book.
47|Auction imbalance|day|missing|any|A large imbalance before the open or close|The auction ends|Structural flows|Needs the exchanges' auction data.
48|Low-volume node traversal|swing|to_test|wild|Enters a zone where little was ever traded|The next busy zone|Liquidity|Daily volume gives a rough version.
49|Supply-demand zone retest|swing|to_test|side|Returns to a zone of earlier heavy buying|The zone breaks|Behaviour|Close to Breakout and retest, which showed no edge.
50|Liquidity replenishment|scalper|missing|any|Waiting orders return after heavy trades|They stop returning|Liquidity|Needs the order book.
51|Gamma exposure regime|macro|partial|any|Dealers' hedging calms or feeds moves|The reading changes|Structural flows|Useful for risk, not direction: swings were 20% a year when gamma was lowest, against 14% otherwise.
52|Options strike breakout|day|missing|any|Passes a price with heavy open options|Back under it|Structural flows|Options history only starts on December 22, 2026.
53|Gamma squeeze|event|missing|up|Rising price, heavy call buying|Call buying fades|Structural flows|Options history only starts on December 22, 2026.
54|Unusual options activity|event|missing|any|Option volume far above normal|The event passes|Information|Options history only starts on December 22, 2026.
55|Volatility risk premium|macro|missing|quiet|Options cost more than the swings that follow|Swings overtake the price paid|Risk premium|Options history only starts on December 22, 2026. Rare, very large losses.
56|Volatility term structure|macro|partial|wild|VIX above its three-month version marks stress|The order returns to normal|Volatility|Useful for risk: swings were 32% a year in stress against 15%. The S&P's next month was no worse.
57|Volatility skew|macro|missing|any|Downside protection unusually dear or cheap|Back to normal|Volatility|Options history only starts on December 22, 2026.
58|Earnings volatility|event|missing|any|Options expect a bigger or smaller move than usual|The report|Volatility|Options history only starts on December 22, 2026.
59|Dispersion trading|neutral|missing|any|Index options against options on its stocks|The gap closes|Volatility|Needs options history on many stocks.
60|Delta-neutral volatility|neutral|missing|any|Trade the size of moves, not direction|Swings change|Volatility|Options history only starts on December 22, 2026.
61|ETF flow momentum|position|missing|up|Money keeps entering a sector's funds|The flow turns|Structural flows|Needs daily fund share counts. Off-exchange buying of the whole market (DIX) did not predict it (t 0.8).
62|Institutional ownership changes|position|missing|any|Large funds add to a stock|They sell|Information|Needs quarterly 13F filings, free from the SEC.
63|Insider transactions|event|no_edge|any|Three or more insiders buy within a month|63 days|Information|934 buys gained 7.1% each, 1.5 points ahead of the S&P, but not ahead of the average stock since 2021.
64|Corporate buybacks|investor|no_edge|any|Share count down 3% in a year (short: up 10%)|63 days, then re-rank|Fundamental change|11,683 buys, 0.1 and 0.7 points ahead. Heavy share sellers lagged since 2021 only.
65|Short squeeze|event|no_edge|up|15% or more sold short, a 20-day high on double volume|10 days|Structural flows|1,362 buys gained 1.9% in 10 days, 1.5 points ahead, but driven by a few months.
66|Crowded long unwind|swing|no_edge|down|A top yearly winner falls through its 50-day average on volume|21 days|Structural flows|2,903 shorts lost 1.2% each.
67|Index inclusion|event|missing|any|Buy before index funds must|The change takes effect|Structural flows|Needs announcement dates.
68|Index rebalancing|event|missing|any|Forced buying and selling on known days|The day after|Structural flows|Needs the change lists.
69|Forced liquidation|swing|no_edge|wild|Down 20% in five days on triple volume without earnings, then an up day|10 days|Market constraints|1,384 buys, slightly behind the average stock.
70|Futures positioning|macro|no_edge|any|Leveraged funds at their most short in three years|Positions normalise|Structural flows|The S&P did worse, not better, in the next month.
71|Sentiment divergence|swing|no_edge|any|News tone improves while the price falls|21 days|Behaviour|Too short a history, and level since 2021.
72|Panic reversal|macro|no_edge|wild|VIX was over 30 and has dropped a fifth|21 days|Behaviour|The S&P gained 1.4% in the next month against 0.8% otherwise, but only in the later half.
73|Euphoria exhaustion|swing|no_edge|any|Up 50% in a month, then a 10-day low|21 days|Behaviour|2,292 shorts lost 2.0% each, with very large losses to 2020.
74|News overreaction|event|on_trial|any|Short a jump of 10% or more with no story and no earnings behind it|21 days|Behaviour|Our Jump fade, the one setup here that passed our tests: 1.3 points ahead of the S&P over 21 days. Big drops did not bounce.
75|News underreaction|event|to_test|any|Material news with a small move|The move comes, or two weeks|Information|Needs the headlines sorted by meaning; saving started in December 2026.
76|Narrative momentum|position|to_test|up|A theme's news and prices rise together|The theme's trend ends|Behaviour|Theme lists exist; headline history has just started.
77|Analyst sentiment reversal|event|missing|any|Ratings and estimates turn|They turn back|Information|Needs the history of analyst ratings.
78|Expectations mismatch|event|no_edge|any|Missed but rose 4% (short: beat but fell 4%)|21 days|Information|Worked for buys to 2020, not since. Shorts lost money.
79|Retail sentiment extremes|macro|missing|any|Small investors all on one side|Back to normal|Behaviour|Needs a survey or retail-flow history.
80|Disposition effect|swing|to_test|any|Holders sell gains early and keep losers|21 days|Behaviour|Can be built from past prices and volume.
81|Interest-rate sensitivity|macro|to_test|any|Own what gains from the way rates move|Rates turn|Macro repricing|Rates and prices are on disk.
82|Yield curve|macro|no_edge|any|Three-month rates above ten-year|The curve turns up|Macro repricing|The S&P's next month was no worse when inverted (1.0% against 0.8%).
83|Credit spread divergence|macro|no_edge|down|Stocks rise while credit spreads widen|They agree again|Macro repricing|The S&P's next month was no worse. Better used as a warning than a trade.
84|Dollar sensitivity|macro|to_test|any|Own what gains from the dollar's direction|The dollar turns|Macro repricing|Dollar and prices are on disk.
85|Commodity-equity divergence|position|next|any|Producers lag or lead their commodity|The gap closes|Relative mispricing|Oil, gas and metal funds are on disk.
86|Inflation regime|macro|to_test|any|Shift with inflation and growth|The regime changes|Macro repricing|Inflation history is on disk.
87|Monetary policy surprise|macro|no_edge|any|Two-year yield rising over 63 days (avoid stocks)|It stops rising|Macro repricing|The S&P gained 0.6% in the next month against 1.0% otherwise; weak (t 1.0).
88|Global lead-lag|macro|to_test|any|Overseas markets move first|The next open|Information|Country funds are on disk.
89|Financial conditions|macro|no_edge|down|Conditions tighter than three months ago (avoid)|They ease|Macro repricing|The S&P gained 0.6% against 0.9%, both halves alike, but weak (t 0.6).
90|Risk-on, risk-off rotation|macro|to_test|any|Move between stocks, bonds, gold and cash|Appetite changes|Risk premium|Fund history is on disk.
91|Merger arbitrage|event|missing|any|Buy under the agreed takeover price|The deal closes or breaks|Risk premium|Needs deal terms. We already detect stocks held at a deal price.
92|Spin-offs|event|missing|any|A new company is sold without thought|A year|Market constraints|Needs spin-off dates.
93|Restructuring|investor|to_test|any|Debt falls and margins recover|Recovery stalls|Fundamental change|Company statements are on disk.
94|Regulatory catalyst|event|missing|any|A ruling or approval changes the value|The decision is priced|Information|Needs a dated list of decisions.
95|Residual momentum|neutral|no_edge|any|Strength left after removing the industry's move|A month, then re-rank|Persistence|0.5 points ahead to 2020, level since.
96|Factor rotation|neutral|next|any|Favour the style that is working|Leadership changes|Persistence|Styles behaved very differently before and after 2021.
97|Statistical lead-lag|neutral|no_edge|any|One asset regularly moves first|The link breaks|Information|Index after its largest stocks looked good until 2024, then stopped.
98|Calendar patterns|macro|no_edge|any|Month-end and seasonal habits|The window closes|Structural flows|Turn of the month and seasonal months showed no edge.
99|Cross-asset carry|macro|missing|quiet|Hold what pays more than it costs|Calm ends|Risk premium|Needs futures and currency rates.
100|Machine learning ensemble|neutral|to_test|any|Let a model weigh signals that already passed|Results drift from the test|Relative mispricing|Waits until enough single signals pass; a model cannot rescue weak ones.
101|Quality plus momentum|neutral|no_edge|any|High profit on assets and a top 12-month return|A month, then re-rank|Risk premium|Tested with number 37: 0.2 points ahead (t 0.2).
102|Stock-specific strength|neutral|no_edge|any|Rising for its own reasons|A month, then re-rank|Persistence|Tested with number 95: faded after 2020.
103|Industry earnings wave|event|partial|any|A strong report when two others in the industry, and 15% of it, also had one|21 days|Information|2,148 buys gained 1.5% each, 0.6 points ahead to 2020 and 0.7 since, but uneven from month to month (t 0.3; an earlier version held as a group reached 1.7).
"""
_KEYS = ("n", "name", "persona", "status", "when", "entry", "exit", "why", "note")


def strategies() -> list[dict]:
    out = []
    for line in _ROWS.strip().split("\n"):
        p = line.split("|")
        if len(p) != len(_KEYS):
            raise ValueError(f"strategy row has {len(p)} parts: {line[:60]}")
        x = dict(zip(_KEYS, p)) | {"n": int(p[0])}
        out.append(x | {"family": next(f for f, a, b in FAMILIES if a <= x["n"] <= b)})
    return out

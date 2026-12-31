"""The words of the trading system: who trades how, every signal it reads, and the 40 strategies of the user's notes with where each one stands here.
Statuses are ours and quote docs/DECISIONS.md and webapp/backend/strategy_library.py; change them together."""
from __future__ import annotations

STATUS = {"on_trial": "On trial, making leads", "next": "Being tested next", "to_test": "Can be tested", "no_edge": "No edge so far", "partial": "Promising, not proven", "missing": "Missing data"}

# key, name, holds for, what it trades on, data we have, data we lack
PERSONAS = [
    ("scalper", "Scalper", "Seconds to minutes", "Order book and order flow", "Live prices while the market is open", "Order book and trade-by-trade history"),
    ("day", "Day trader", "Minutes to hours", "Opening range, VWAP, gaps, news", "One-minute history for 46 names since 2021, live prices, news", "One-minute history for the whole market, needed to test stocks in the news"),
    ("momentum", "Momentum trader", "Days to weeks", "Strength that continues, with volume", "Daily prices and volume, news", ""),
    ("swing", "Swing trader", "2 days to several weeks", "Dips, breakouts and earnings reactions", "Daily prices, volume and earnings dates", ""),
    ("position", "Position trader", "Weeks to months", "Long trends, industry leadership, company growth", "Prices, industries, themes, company statements since 1983", "History of analyst estimate changes"),
    ("investor", "Investor", "Months to years", "Value, quality and growth", "Company statements with their filing dates", ""),
    ("event", "Event trader", "Hours to months", "Earnings, news, company events", "Earnings since 2010, headlines, insider trades", "Merger terms, spin-off and index-change dates"),
    ("neutral", "Buy-and-short trader", "Days to months", "Strong against weak, so the market matters less", "Everything the Daily Book uses", ""),
    ("macro", "Macro trader", "Days to months", "Rates, currencies, commodities, economies", "Macro series, 95 funds, market breadth since 1990", "Futures prices"),
]

# group, signal, what it tells, what it is read from, state: lead (decides a lead), shown (on the card or page, decides nothing), next (being added), missing
SIGNALS = [
    ("Trend", "Direction in five windows", "Price against its 1, 2, 3, 6 and 12 month averages, and whether each average is rising", "Daily prices", "lead"),
    ("Trend", "Highs and lows", "Whether highs and lows are both climbing, or both falling", "Daily prices", "lead"),
    ("Trend", "Trend age", "Emerging, established, stretched, resting or fading", "The five windows together", "shown"),
    ("Relative strength", "Against the S&P 500", "Ahead or behind by more than half the stock's own normal move", "Daily prices", "lead"),
    ("Relative strength", "Industry and theme wave", "Share of the group's stocks in a strong trend", "Stock grades by group", "shown"),
    ("Price action", "Dip from the recent high", "How far it has pulled back", "Daily prices", "lead"),
    ("Price action", "Turning up", "A close above the last three closes", "Daily prices", "lead"),
    ("Price action", "Recent jump or drop", "Moves of 1 to 10 days that tend to reverse", "Daily prices", "lead"),
    ("Price action", "Tight trading range", "Quiet trading that can come before a big move", "Bollinger bands", "lead"),
    ("Volume and flow", "Money flow", "Whether volume came on up days or down days", "Daily prices and volume", "lead"),
    ("Volume and flow", "Share of volume sold short", "Short selling over five days", "FINRA", "lead"),
    ("Volume and flow", "Order book", "Waiting buyers against waiting sellers", "Not collected", "missing"),
    ("Company", "Profit, sales and cash growth", "Latest quarter against a year ago, known from its filing date", "Company statements", "lead"),
    ("Company", "Earnings surprise", "Reported profit against the analysts' estimate", "Earnings reports", "lead"),
    ("Company", "Value and quality", "Price against profit, margins, debt", "Company statements", "next"),
    ("Company", "Estimate changes", "Analysts raising or cutting forecasts", "Only today's estimates are stored", "missing"),
    ("Catalyst", "Next earnings date", "Warns when a report falls inside the holding time", "Earnings calendar", "shown"),
    ("Catalyst", "Industry earnings wave", "Several companies in one industry reporting strongly, or badly", "Earnings and prices", "next"),
    ("Catalyst", "News", "What the headline is about, not its tone", "Headlines", "next"),
    ("Market", "S&P 500 against its long average", "Whether the wind is behind buys or shorts", "SPY", "shown"),
    ("Market", "Breadth", "How many stocks are above their own 200-day average", "Daily prices", "shown"),
    ("Consistency", "Share of days ahead of the S&P", "Whether gains come steadily or in one jump", "Daily prices", "shown"),
]

# number in the notes, name, persona, status, what we know
STRATEGIES = [
    (1, "Order book imbalance", "scalper", "missing", "Needs the order book."),
    (2, "Order flow momentum", "scalper", "missing", "Needs trade-by-trade history."),
    (3, "Liquidity sweep reversal", "scalper", "missing", "Needs the order book."),
    (4, "Micro pullback", "scalper", "to_test", "Only on the 46 names with one-minute history."),
    (5, "Spread capture", "scalper", "missing", "Needs exchange-speed systems."),
    (6, "VWAP micro reversion", "scalper", "no_edge", "Our VWAP trades fell short on 46 names (best t 1.9)."),
    (7, "Absorption reversal", "scalper", "missing", "Needs the order book."),
    (8, "Opening range breakout", "day", "no_edge", "Failed on 46 fixed names. Worth a retest on stocks in the news, once we have their one-minute history."),
    (9, "VWAP trend continuation", "day", "no_edge", "VWAP trades fell short on 46 names (best t 1.9)."),
    (10, "VWAP reclaim", "day", "no_edge", "VWAP trades fell short on 46 names (best t 1.9)."),
    (11, "Gap and go", "day", "no_edge", "Following gaps failed on 46 names."),
    (12, "Gap fade", "day", "partial", "Fading gaps above 4% looked better (t 1.7), but was not the version chosen in advance."),
    (13, "Previous-day breakout", "day", "to_test", "Only on the 46 names with one-minute history."),
    (14, "Relative strength trading", "day", "no_edge", "The 10:00 version stopped working after 2024."),
    (15, "Failed breakout reversal", "day", "to_test", "Only on the 46 names with one-minute history."),
    (16, "Intraday range trading", "day", "to_test", "Only on the 46 names with one-minute history."),
    (17, "Afternoon continuation", "day", "no_edge", "The first half hour did not predict the last."),
    (18, "Volume expansion breakout", "momentum", "no_edge", "57,000 breakouts since 2014 did slightly worse than the average stock."),
    (19, "Catalyst momentum", "momentum", "no_edge", "Trending stocks with solid news showed no edge. The news trades on the Morning plan keep their own record."),
    (20, "Volatility contraction breakout", "momentum", "next", "Quiet trading is one of our best buy signals (t 2.7), below the bar on its own."),
    (21, "52-week high breakout", "momentum", "no_edge", "No pass at any holding time (best t 1.4)."),
    (22, "Sector momentum", "momentum", "partial", "Strong industries kept leading in 4 to 5 of 5 periods (t 2.0 to 2.6)."),
    (23, "Cross-sectional momentum", "momentum", "no_edge", "Ranking stocks on 12-month returns did not pass (best t 1.5)."),
    (24, "Time-series momentum", "momentum", "partial", "On eight funds since 2005: 5.5% a year against 7.1% for holding them, with a worst fall of 9% against 35%."),
    (25, "Trend pullback", "swing", "on_trial", "Our leader dip. A plainer version showed no edge; this one adds company growth."),
    (26, "Mean reversion", "swing", "next", "Buying weakness failed in all markets together. Next: sideways markets only."),
    (27, "Breakout and retest", "swing", "to_test", "Daily prices are enough."),
    (28, "Post-earnings drift", "event", "next", "Shorting misses passes at 2 and 5 days, buying beats gains little. Next: several strong or weak reports in one industry."),
    (29, "Oversold recovery", "swing", "no_edge", "RSI and similar indicators: 0 of 108 tests passed."),
    (30, "Pairs trading", "neutral", "no_edge", "32,000 cases on industry funds averaged zero. Pairs of single stocks are not tested."),
    (31, "Long-term trend following", "position", "partial", "Calmer returns, not higher ones, on eight funds since 2005."),
    (32, "Earnings revision momentum", "position", "missing", "Needs the history of analyst estimates."),
    (33, "Sector rotation", "position", "partial", "Industry leadership lasts, below our bar."),
    (34, "Global macro", "macro", "missing", "Needs futures prices. Timing the S&P with economic data failed."),
    (35, "Fundamental turnaround", "position", "to_test", "Company statements with filing dates are on disk."),
    (36, "Value investing", "investor", "to_test", "Company statements with filing dates are on disk."),
    (37, "Quality investing", "investor", "to_test", "Company statements with filing dates are on disk."),
    (38, "Growth at a reasonable price", "investor", "to_test", "Company statements with filing dates are on disk."),
    (39, "Carry and volatility premium", "macro", "missing", "Options history only starts on December 22, 2026."),
    (40, "Multi-factor investing", "neutral", "on_trial", "Our Daily Book combines 11 signals, 100 buys and 100 shorts."),
]

DIP_RULE = {
    "name": "Leader dip", "side": "buy", "persona": "Swing trader",
    "idea": "A growing company in a strong six-month rise pulls back. Buy when the price turns up again.",
    "rules": ["Strong six-month trend, and at least a medium three-month one", "Profit, sales and cash flow all growing", "5% to 15% below its highest close of the last 20 days",
              "Buy after a close above the last three closes", "Sell after 21 trading days"],
    "record": "Past trades: +1.6% on average in 2014 to 2020 and again since 2021. 55% gained, by 10.0% on average; the rest lost 8.5%. Against the S&P 500 it was 0.6 and 0.4 points ahead.",
    "warning": "Not proven. It was the steadiest of 150 rule sets, picked after seeing both periods, and the lead over the S&P could be luck.",
}
BOOK_RULE = {
    "name": "Daily Book", "side": "both", "persona": "Buy-and-short trader",
    "idea": "Rank every stock on 11 signals, buy the best 100 and short the worst 100, and rebuild the list every day.",
    "rules": ["Score each signal from 0 (worst) to 100 (best) against all other stocks", "Average the signals inside each group, then average the groups", "Buy the highest and short the lowest, balanced across sectors",
              "Decide again every evening: a stock that drops off the list is closed"],
    "record": "Past test 2022 to 2026: about +38% a year, 78% of months up.",
    "warning": "Not proven. In its first version the shorts lost 5% to 8% a year from 2014 to 2021, and this version was partly chosen on the years it was judged on. It was tested as 200 stocks together, so one pick alone says little.",
}


def payload() -> dict:
    p = [dict(zip(("key", "name", "hold", "edge", "have", "lack"), x)) for x in PERSONAS]
    s = [dict(zip(("n", "name", "persona", "status", "note"), x)) for x in STRATEGIES]
    for x in p:
        mine = [y for y in s if y["persona"] == x["key"]]
        x["count"], x["live"] = len(mine), [y["name"] for y in mine if y["status"] == "on_trial"]
        x["next"] = [y["name"] for y in mine if y["status"] == "next"]
    return {"status": STATUS, "personas": p, "strategies": s, "signals": [dict(zip(("group", "name", "tells", "source", "state"), x)) for x in SIGNALS],
            "rules": {"dip": DIP_RULE, "book": BOOK_RULE}}

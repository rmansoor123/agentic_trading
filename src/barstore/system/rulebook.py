"""The words of the trading system: who trades how, every signal it reads, and the rules behind each lead. The strategies are in library.py."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

from barstore.system import library

STATUS = {"hypothesis": "Hypothesis", "research_candidate": "Research candidate", "conditional": "Conditional edge", "promising": "Ahead, may be luck", "under_validation": "Under validation", "historical": "Historically validated", "forward": "Forward validated",
          "rejected": "Rejected in the tested version", "inconclusive": "Inconclusive", "suspended": "Suspended", "missing": "Missing data"}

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
    ("Catalyst", "News", "Whether any story explains a jump", "Headlines", "lead"),
    ("Relative strength", "Industry leadership", "Six-month rank of the industry, and of the stock against its own industry", "Daily prices", "lead"),
    ("Market", "S&P 500 against its long average", "Sector leaders are only bought above it; elsewhere it is a warning", "SPY", "lead"),
    ("Market", "Trend strength and momentum", "How firmly the index is moving, and whether it is speeding up", "SPY", "shown"),
    ("Market", "Volatility and stress", "The size of swings to expect", "VIX and its three-month version", "shown"),
    ("Market", "Credit, conditions and rates", "Whether money is getting tighter", "Federal Reserve data", "shown"),
    ("Market", "Dealer hedging", "Whether options dealers calm or feed moves", "Gamma estimate", "shown"),
    ("Market", "Breadth", "How many stocks are above their own 200-day average", "Daily prices", "shown"),
    ("Consistency", "Share of days ahead of the S&P", "Whether gains come steadily or in one jump", "Daily prices", "shown"),
]

DIP_RULE = {
    "name": "Leader dip", "side": "buy", "persona": "Swing trader",
    "idea": "A growing company in a strong six-month rise pulls back. Buy when the price turns up again.",
    "rules": ["Strong six-month trend, and at least a medium three-month one", "Profit, sales and cash flow all growing", "5% to 15% below its highest close of the last 20 days",
              "Buy after a close above the last three closes", "Sell after 21 trading days"],
    "record": "5,427 trades since 2014, after costs and with companies that no longer trade: +0.9% on average, 53% gained, 0.2 points ahead of the average stock (likely between −0.5 and +0.9) and 0.1 behind the S&P 500.",
    "warning": "Not proven. It was the steadiest of 150 rule sets, picked after seeing the results. The lead was larger in an older test that left out costs and companies now gone.",
}
BOOK_RULE = {
    "name": "Daily Book", "side": "both", "persona": "Buy-and-short trader",
    "idea": "Rank every stock on 11 signals, buy the best 100 and short the worst 100, and rebuild the list every day.",
    "rules": ["Score each signal from 0 (worst) to 100 (best) against all other stocks", "Average the signals inside each group, then average the groups", "Buy the highest and short the lowest, balanced across sectors",
              "Decide again every evening: a stock that drops off the list is closed"],
    "record": "Replayed with companies now gone, before costs: +21% a year from 2014 to 2021 and +37% from 2022 to 2026, with 66% and 70% of months up.",
    "warning": "Not proven. It replaces about half its stocks every day, and at our assumed costs that takes more than it makes. The shorts lost 5% a year from 2014 to 2021, and it was partly chosen on the years it was judged on. It was tested as 200 stocks together, so one pick alone says little.",
}

SECTOR_RULE = {
    "name": "Sector leaders", "side": "buy", "persona": "Momentum trader",
    "idea": "Find the industries that have led for six months, then the strongest stocks inside them.",
    "rules": ["Its industry is in the top fifth over six months", "It is in the top fifth of all stocks for how far it beat its own industry", "Chosen at the end of each month and held for 21 trading days", "Only while the S&P 500 is above its 200-day average"],
    "record": "7,442 trades since 2014, with the market rule and after costs: +0.9% a trade, 48% gained, 0.4 points ahead of the average stock (likely between −1.0 and +1.9). It was 1.5 ahead to 2020 and 0.6 behind since. Without the market rule: +1.8% a trade, 0.8 points ahead.",
    "warning": "Not proven. The market rule was added after seeing the results: it helped before 2014 and has cost points since, because the best trades came with the S&P below its average. On 2003 to 2013 the buys were 0.2 points ahead (an older test on companies that still trade).",
}

JUMP_RULE = {
    "name": "Jump fade", "side": "short", "persona": "Event trader",
    "idea": "A stock leaps in one day and nobody can say why. Such jumps tend to fall back as the excitement fades.",
    "rules": ["Up 10% or more in the last session", "No story found in the news and no earnings report", "$20M or more traded a day", "Short at the next open, buy back after 21 trading days"],
    "record": "Without the news filter, 12,366 trades since 2014, after costs and with companies that no longer trade: −0.2 points against the average stock (likely between −1.7 and +1.4), 45% gained. With the filter, an older test on companies that still trade found a lead of 1.3 points over the S&P 500.",
    "warning": "Not validated. The lead depends on the news filter, and headlines exist only for companies that still trade, so it cannot be tested fairly. The worst trade lost over seven times its size. Search the news yourself first: a jump on a takeover does not fall back.",
}


RESULTS = json.loads((Path(__file__).parent / "results.json").read_text())
_OLD_NOTE = re.compile(r"^Baseline test: (?:(?:Buys|Shorts) [^.]*(?:\.\d[^.]*)*?against the average stock\. ?)+")


def baseline(n: int) -> tuple[str, str] | None:
    """(status, sentence) of a strategy from the one results file, so that no page can show other figures."""
    mine = sorted((r for r in RESULTS["traded"] if r["n"] == n), key=lambda r: r["side"])
    if not mine:
        return None
    grades = {r["grade"] for r in mine}
    status = next(s for g, s in (("under validation", "under_validation"), ("promising", "promising"), ("inconclusive", "inconclusive"), ("restricted", "missing"), ("few", "missing"), ("rejected", "rejected")) if g in grades)
    f = lambda v: f"{math.floor(v * 10 + 0.5) / 10:+.1f}".replace("-", "−").replace("+0.0", "0.0").replace("−0.0", "0.0")
    text = " ".join(f"{'Buys' if r['side'] == 'buy' else 'Shorts'} {f(r['net'])}% a trade after costs, {f(r['ex'])} points against the average stock: {RESULTS['labels'][r['grade']].lower()}." for r in mine)
    return status, "Baseline test: " + text


def payload() -> dict:
    p = [dict(zip(("key", "name", "hold", "edge", "have", "lack"), x)) for x in PERSONAS]
    s = [dict(y) for y in library.strategies()]
    for x in p:
        mine = [y for y in s if y["persona"] == x["key"]]
        x["count"], x["live"] = len(mine), [y["name"] for y in mine if y["status"] == "under_validation"]
        x["next"] = [y["name"] for y in mine if y["status"] == "research_candidate"]
    for y in s:                                                  # after the lists above: a rule can make leads on probation while its plain version is inconclusive
        if b := baseline(y["n"]):
            y["status"], y["note"] = b[0], " ".join(x for x in (b[1], _OLD_NOTE.sub("", y["note"]).strip()) if x)
    return {"status": STATUS, "results": RESULTS, "personas": p, "strategies": s, "signals": [dict(zip(("group", "name", "tells", "source", "state"), x)) for x in SIGNALS],
            "families": [f for f, _, _ in library.FAMILIES], "when": library.WHEN,
            "rules": {"dip": DIP_RULE, "book": BOOK_RULE, "sector": SECTOR_RULE, "jump": JUMP_RULE}}

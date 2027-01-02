"""The strategy library: known trading strategies, who uses them, where they were documented, and
what OUR data says. `status` is ours, never the literature's:

passed      cleared the lab's bar (t >= 3, 4 of 5 periods, up and down markets)
mixed       right direction but short of the bar, or still on probation
failed      tested here with no usable edge
can_test    not tested; the data is already on disk
needs_data  not testable until the named data is bought or collected
out_of_reach needs speed, access or legal work this app does not have

Results quote docs/DECISIONS.md and data/lab/results.parquet; update both in the same commit.
"""
from __future__ import annotations

FADE = ("passed", "Only for jumps. Jumps of 10%+ without earnings news fell back: 1.1 points against SPY in 5 days, 2.3 in 21. "
        "Big drops did not bounce, not even on panic days.")

STATUS = {"passed": "Signal held up, before costs", "mixed": "Mixed results", "failed": "Did not hold up",
          "can_test": "Can test now", "needs_data": "Needs data", "out_of_reach": "Out of reach"}

# (name, how it makes money, who uses it, typical hold, source, status, our result or what is missing)
_GROUPS: list[tuple[str, list[tuple]]] = [
    ("Overreaction and reversal", [
        ("Short-term reversal", "Stocks that jumped or fell hard over days drift back as the rush of orders fades.", "Statistical-arbitrage funds, market makers", "1–10 days", "Jegadeesh 1990; Lehmann 1990", "passed", "Shorting recent jumps passes at 2, 5 and 21 days (t up to 5.4). It drives the home-page list. Buying recent losers does not pass."),
        ("Fade big one-day moves", "Buy panics and short euphoria after an outsized day.", "Contrarian traders, event desks", "1–21 days", "Chan 2003; Savor 2012", *FADE),
        ("Lottery stocks", "Buyers overpay for stocks with occasional huge up days.", "Quant equity funds (short side)", "Days to a month", "Bali, Cakici & Whitelaw 2011", "passed", "Shorting them passes at 2 days, and at 5 for the skew version."),
        ("Long-term reversal", "Losers of the past 3–5 years beat past winners.", "Deep-value investors", "1–5 years", "De Bondt & Thaler 1985", "failed", "Past losers did slightly worse, not better (t -0.7)."),
        ("Oversold bounce (RSI)", "Buy a sharp dip in a stock showing extreme weakness.", "Swing traders", "1–5 days", "Connors & Alvarez 2009", "failed", "RSI does not pass in the lab, nor do 107 other tests of RSI, MACD, stochastic and similar indicators, 2014 to 2026."),
        ("Bollinger-band reversion", "Trade back to the average after a stretch outside the bands.", "Retail and swing traders", "Days", "Bollinger 2001", "failed", "Buying the close back inside the lower band trailed the S&P 500; shorting the upper one lost money. 0 of 6 tests passed."),
    ]),
    ("Trend and momentum", [
        ("12-month momentum", "Winners of the past year keep winning.", "AQR and most quant equity funds", "1–12 months", "Jegadeesh & Titman 1993", "failed", "No pass at any hold (best t 1.5)."),
        ("52-week-high momentum", "Investors hesitate near a yearly high, so good news is priced in slowly.", "Growth and quant investors", "1–6 months", "George & Hwang 2004", "failed", "No pass (best t 1.4)."),
        ("Industry momentum", "Money rotates into winning industries and stays a while.", "Sector-rotation funds", "1–3 months", "Moskowitz & Grinblatt 1999", "mixed", "Positive in 4–5 of 5 periods, t 2.0–2.6, short of the bar."),
        ("Trend following (managed futures)", "Hold what is rising and short what is falling across stocks, bonds, currencies and commodities.", "Winton, Man AHL, Richard Dennis's Turtles", "Weeks to months", "Moskowitz, Ooi & Pedersen 2012", "mixed", "Eight ETFs since 2005: 5.5% a year against 7.1% for holding them, but the worst fall was 9% against 35%. For calmer returns, not higher ones."),
        ("Breakout from a base", "Buy when a tight range breaks upward on volume.", "William O'Neil, Mark Minervini", "Weeks", "O'Neil 1988", "failed", "57,000 breakouts since 2014, with a stop and a target: 0.1% a trade, slightly less than the average stock. No better in strong industries."),
        ("Stocks already running", "Join a stock up 30% in a month at its yearly high.", "Momentum traders", "Days to weeks", "Practitioner rule", "mixed", "19% ran another 20% against 16% for similar stocks, but 14% crashed. A watchlist only."),
        ("Moving-average trend (golden cross)", "Hold above the long average, step aside below it.", "Paul Tudor Jones, tactical funds", "Months", "Brock, Lakonishok & LeBaron 1992; Faber 2007", "failed", "Picking stocks this way does not pass: 0 of 80 moving-average tests did, 2014 to 2026. Buying the first close above the 20- or 60-day average after a long fall did worse than the average stock. Timing an index with it is not tested."),
        ("Pullback in an uptrend", "Buy a quiet dip inside a strong trend.", "Swing traders", "3–10 days", "Practitioner rule", "failed", "109,000 trades since 2014, with a stop and a target: 0.43% each, level with SPY over the same days. In strong industries in a rising market, 0.2 points ahead, t 0.3."),
    ]),
    ("Earnings and news", [
        ("Post-earnings drift", "Prices keep moving in the direction of an earnings surprise for weeks.", "Quant equity and event funds", "Days to 3 months", "Ball & Brown 1968; Bernard & Thomas 1989", "passed", "Shorting misses passes at 2 and 5 days. Buying beats passes at 2–5 days, but the gain is tiny."),
        ("Pre-earnings run-up", "Stocks tend to rise into a scheduled report.", "Event traders", "Days", "Frazzini & Lamont 2007", "mixed", "Beat the average stock in all 5 periods (t 3.1), but only matched SPY: +0.04 points a trade."),
        ("Analyst revisions", "Estimates are raised in steps, and prices follow slowly.", "Quant and fundamental funds", "1–6 months", "Chan, Jegadeesh & Lakonishok 1996", "needs_data", "History of analyst estimates."),
        ("News tone", "Trade the direction of positive or negative coverage.", "News-driven quant funds", "Days", "Tetlock 2007", "failed", "Vendor tone and article counts do not pass (best t 1.6)."),
        ("AI reading of news and filings", "A language model scores what a headline or filing means for the price.", "Large quant funds", "Days", "Lopez-Lira & Tang 2023", "can_test", "Headlines are available through our feed; needs a careful no-hindsight test."),
        ("Changes in annual reports", "Companies that quietly reword their filings tend to do worse.", "Text-based quant funds", "Months", "Cohen, Malloy & Nguyen 2020", "needs_data", "Filing texts, free from the SEC."),
    ]),
    ("Value, quality and company actions", [
        ("Value", "Cheap stocks against profits or assets beat expensive ones over years.", "Warren Buffett's early years, Dimensional, AQR", "1–5 years", "Fama & French 1992", "failed", "Cash flow against price, 2014 to 2026: 0.3 points ahead of the average stock over 63 days (t 0.2). Better since 2021."),
        ("Quality and profitability", "Profitable, stable companies are underpriced.", "Buffett, GMO, AQR", "1–5 years", "Novy-Marx 2013; Asness, Frazzini & Pedersen 2019", "failed", "Gross profit on assets: +0.4 points a month since 2003, t 1.7, and negative since 2021."),
        ("Magic formula", "Rank on cheapness and return on capital together.", "Joel Greenblatt", "1 year", "Greenblatt 2005", "can_test", "Past financial statements are on disk."),
        ("F-Score", "Nine accounting checks separate good cheap stocks from bad ones.", "Value investors", "1 year", "Piotroski 2000", "can_test", "Past financial statements are on disk."),
        ("Low accruals", "Profits backed by cash last longer than accounting profits.", "Quant equity funds", "1 year", "Sloan 1996", "needs_data", "Past financial statements."),
        ("Low asset growth", "Companies that expand fastest tend to disappoint.", "Quant equity funds", "1 year", "Cooper, Gulen & Schill 2008", "needs_data", "Past financial statements."),
        ("Buybacks and share issuance", "Companies buying back shares beat those issuing them.", "Quant and value funds", "6–12 months", "Ikenberry et al. 1995; Pontiff & Woodgate 2008", "failed", "Buying shrinking share counts was 0.4 points ahead of the average stock over 63 days (t 0.5). Shorting heavy issuers worked only since 2021."),
        ("Insider buying", "Executives buying with their own money know something.", "Event and small-cap funds", "1–12 months", "Lakonishok & Lee 2001", "failed", "Best t 2.6 at 2 days, below the bar."),
        ("Following 13F filings", "Copy the best ideas of top managers from quarterly filings.", "Copycat investors", "Months", "Cohen, Polk & Silli 2010", "needs_data", "13F filings, free from the SEC, up to 45 days late."),
        ("Dividend yield", "Hold high, well-covered dividend payers.", "Income funds", "Years", "Litzenberger & Ramaswamy 1979", "can_test", "Dividend history is on disk."),
        ("Activist investing", "Buy a stake and push management for change.", "Carl Icahn, Elliott, Pershing Square", "1–3 years", "Brav et al. 2008", "needs_data", "Following activists needs 13D filings, free from the SEC."),
    ]),
    ("Market-neutral and arbitrage", [
        ("Long/short equity", "Own the best stocks and short the worst, so the market matters less.", "Alfred Winslow Jones, Tiger-style funds", "Weeks to months", "Fama & French 1993 (method)", "mixed", "Our Daily Book holds 100 long and 100 short. Good in replay, on probation live."),
        ("Pairs trading", "When two linked stocks drift apart, bet they close the gap.", "Morgan Stanley's 1980s desk, stat-arb funds", "Days to weeks", "Gatev, Goetzmann & Rouwenhorst 2006", "failed", "On 45 industry ETFs since 2006, 32,000 cases: 53% made money after a week, but the average was zero. Pairs of single stocks are not tested."),
        ("Statistical arbitrage", "Combine many tiny mispricings across thousands of stocks.", "Renaissance, D. E. Shaw, Two Sigma", "Minutes to weeks", "Avellaneda & Lee 2010", "mixed", "Shorting stocks far ahead of their industry ETF gained 0.12% in 10 days, 5 of 5 periods, t 1.8, below the bar. Buying the laggards: no edge."),
        ("Merger arbitrage", "Buy a takeover target below the deal price and wait for completion.", "John Paulson, merger funds", "Months", "Mitchell & Pulvino 2001", "needs_data", "Deal terms and dates."),
        ("Index additions and deletions", "Trade ahead of forced index-fund buying.", "Index-arbitrage desks", "Days", "Shleifer 1986", "needs_data", "Announcement dates. Studies find the effect has shrunk."),
        ("Convertible-bond arbitrage", "Own the convertible bond and short the stock.", "Citadel's early years, convertible funds", "Months", "Mitchell, Pedersen & Pulvino 2007", "out_of_reach", "Needs bond data and institutional access."),
        ("Spin-offs", "Newly separated companies are sold blindly, then recover.", "Joel Greenblatt, special-situation funds", "6–24 months", "Cusatis, Miles & Woolridge 1993", "needs_data", "Spin-off dates."),
    ]),
    ("Low risk and portfolio building", [
        ("Low volatility", "Calm stocks earn more than their risk suggests.", "Low-volatility funds, AQR", "Months", "Ang et al. 2006; Baker, Bradley & Wurgler 2011", "mixed", "Shorting the most volatile stocks reaches t 3.0 at 2 days, but misses other parts of the bar."),
        ("Betting against beta", "Own calm stocks with borrowed money, short the wild ones.", "AQR", "Months", "Frazzini & Pedersen 2014", "failed", "Beta alone shows nothing here (t 0.7)."),
        ("Risk parity", "Balance stocks, bonds and commodities by risk, not by money.", "Ray Dalio (Bridgewater)", "Years", "Asness, Frazzini & Pedersen 2012", "can_test", "Testable with ETFs."),
        ("Volatility targeting", "Hold less when markets are wild and more when calm.", "Pension and multi-asset funds", "Months", "Moreira & Muir 2017", "can_test", "SPY and VIX history is on disk."),
        ("Buy and hold the largest companies", "Own the biggest winners and leave them alone.", "Index investors", "Years", "Our own study", "mixed", "The 27 largest returned 17.2% a year against 13.8% for SPY since 2018, but only matched it in 2008–17."),
    ]),
    ("Big-picture (macro)", [
        ("Global macro", "Make a few large bets on rates, currencies and economies.", "George Soros, Stanley Druckenmiller, Paul Tudor Jones", "Weeks to years", "Practitioner approach", "needs_data", "Futures and currency data, plus judgement a rule cannot copy."),
        ("Timing stocks with economic data", "Own more or less stock as rates, credit and breadth change.", "Tactical funds", "Months", "Welch & Goyal 2008 (sceptical)", "failed", "No input predicts SPY, QQQ or IWM well enough."),
        ("Currency carry", "Borrow in low-rate currencies, lend in high-rate ones.", "Macro funds, banks", "Months", "Lustig, Roussanov & Verdelhan 2011", "needs_data", "Currency and rate data."),
        ("Seasonal patterns", "Stocks repeat their usual strong and weak months.", "Quant funds", "1 month", "Heston & Sadka 2008", "failed", "No edge (t 0.6)."),
        ("Turn of the month", "Stocks gain most around month-end, as salaries and pensions are invested.", "Index and futures traders", "4 days", "Lakonishok & Smidt 1988", "failed", "Weak over SPY's whole history (t 1.3) and gone since 2013."),
        ("Drift before Fed meetings", "Stocks rose in the day before Fed decisions.", "Index traders", "1 day", "Lucca & Moench 2015", "can_test", "Needs a list of past Fed dates, which is public."),
    ]),
    ("Day trading and scalping", [
        ("Opening-range breakout", "Trade the break of the first minutes' high or low.", "Toby Crabel, day traders", "Hours", "Crabel 1990", "failed", "Out-of-sample t 0.5 on 46 names."),
        ("Gap trades", "Follow or fade an overnight gap.", "Day traders", "Hours", "Practitioner rule", "failed", "Following gaps fails. Fading gaps above 4% looked better (t 1.7) but is unproven."),
        ("VWAP trades", "Trade around the day's average traded price.", "Execution desks, day traders", "Minutes to hours", "Practitioner rule", "failed", "Best t 1.9, below the bar."),
        ("First half-hour predicts the last", "The early move tends to repeat into the close.", "Index day traders", "30 minutes", "Gao, Han, Li & Zhou 2018", "failed", "Out-of-sample t -0.5."),
        ("Leader-follower", "Trade the index after its largest stocks move first.", "Fast traders", "Minutes", "Lo & MacKinlay 1990", "failed", "Looked good until 2024 (t 3.7), then stopped working."),
        ("Overnight against daytime", "Most stock gains have come overnight rather than during the day.", "Quant funds", "Overnight", "Lou, Polk & Skouras 2019", "mixed", "True for SPY since 1993 (t 2.7) but fading, and simply holding earned more."),
        ("Market making and scalping", "Earn the gap between buyers and sellers thousands of times a day.", "Citadel Securities, Virtu, Jane Street", "Seconds", "Avellaneda & Stoikov 2008", "out_of_reach", "Needs order-book data and exchange-speed systems."),
    ]),
    ("Options and volatility", [
        ("Selling options (volatility premium)", "Option buyers overpay for insurance on average.", "Volatility funds", "Weeks", "Coval & Shumway 2001; Carr & Wu 2009", "needs_data", "Options history; we have collected it since December 22, 2026. Losses can be sudden and very large."),
        ("Covered calls", "Own the stock and sell someone the right to buy it higher.", "Income investors", "Weeks", "Whaley 2002", "needs_data", "Options history."),
        ("Tail-risk hedging", "Hold cheap crash insurance that pays off rarely and hugely.", "Nassim Taleb, Mark Spitznagel (Universa)", "Years", "Taleb 2007 (idea)", "needs_data", "Options history."),
        ("Options skew as a warning", "Expensive downside puts hint at bad news coming.", "Quant and options desks", "Days to weeks", "Xing, Zhang & Zhao 2010", "needs_data", "Options history; collection has started."),
        ("Dealer hedging (gamma)", "Dealers' hedging calms or amplifies the market.", "Index options desks", "1 day", "Barbon & Buraschi 2020", "can_test", "A daily market-wide series since 2011 is on disk."),
    ]),
    ("Order flow and short interest", [
        ("High short interest", "Heavily shorted stocks tend to lag.", "Quant equity funds", "1–3 months", "Desai et al. 2002; Boehmer, Jones & Zhang 2008", "failed", "Short interest did not pass. Of 84 flow tests one did: 5-day short volume, +0.23% in 5 sessions."),
        ("Short squeeze", "Buy heavily shorted stocks as shorts are forced to cover.", "Event traders", "Days", "Practitioner rule", "can_test", "Short interest history is on disk. It is also the main danger to our own shorts."),
        ("Following institutional buying", "Follow signs of large buyers in volume and price.", "Richard Wyckoff's followers, flow traders", "Days to weeks", "Wyckoff 1930s", "failed", "Accumulation and money-flow measures do not pass."),
    ]),
]


def library() -> dict:
    """The whole library."""
    groups = []
    for title, rows in _GROUPS:
        items = []
        for name, how, who, hold, source, status, ours in rows:
            items.append({"name": name, "how": how, "who": who, "hold": hold, "source": source, "status": status, "ours": ours})
        groups.append({"group": title, "strategies": items})
    return {"status": STATUS, "groups": groups, "count": sum(len(g["strategies"]) for g in groups)}

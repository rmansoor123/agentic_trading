# One trading system: design (DRAFT, waiting for the user's approval)

**Why.** Months of work gave many pages and tests but no single method that ends in trades. The user wants a methodical system, step by step, with buys and shorts, ready before 6:30 AM PT, and wants me to propose it.

## The daily method
1. **Market:** S&P against its 200-day average, plus the macro view. Shown beside every trade.
2. **Waves:** industries AND themes, graded at 1, 2, 3, 6 and 12 months. Themes come from the 95 funds plus own stock lists (cybersecurity first), because the vendor's industries hide them.
3. **Stocks:** trend grade, company growth, reason (earnings, news).
4. **Setup:** only written strategies, each with entry, exit and holding time.
5. **Trade list:** buys and shorts, each with the strategy's name, reason and its own record.
6. **Scorecard:** every pick followed to its exit. After 30 finished trades a strategy is kept or dropped.

## Strategies, in order
| | Rule | Evidence so far |
|---|---|---|
| A. Daily Book, buys + shorts together | existing combined score | past test 2022-26 about +38% a year, 78% of months up; live +5.5% in 6 days |
| B. Leader dip, buy | growing, strong 6 months, 5-15% dip, then a close above the last three; sell after 21 sessions | +1.6% a trade 2014-20, +1.6% since 2021, 55% won, 0.6 and 0.4 points ahead of SPY; weak statistically |
| C. Earnings wave, buy + short | several companies in one industry report strongly (or badly) and jump (or drop) | first look +0.68% a month, t 1.7; rules to be tested before mid-January |
Next to test: bases breaking out inside a leading theme, clusters of insider buying, failed rallies in falling industries. The user's bot ideas join the same queue.

**Shorts:** 106 stand-alone rule sets lost money on average in one or both periods, so shorts run beside buys in A until a stand-alone one passes.

## Approaches considered
- **One method with a few named strategies (recommended):** each can be judged and dropped by itself.
- One score from every signal: simpler to read, but hides which part works; the Daily Book already does this and stays as A.
- More screens and pages: rejected, this is what has not led to trades.

## Where
One new page, "Trading system", showing the six steps top to bottom. Existing pages stay and are linked from their step. Picks also go to the Morning plan and are followed on Practice trades.

## Build order
1. Themes and trend grades. 2. Strategies A and B with picks and scorecard. 3. Strategy C, tested first. 4. The test queue.

**Not included:** real orders, day trading and scalping (later).

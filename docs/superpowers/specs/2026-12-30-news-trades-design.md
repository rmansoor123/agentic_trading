# News trades today: a group of stocks moving on one story (2026-12-30)

Rules written before any result was seen. The user asked for tradeable news before the open, for buys and shorts.

- **Stocks**: common, last close $5+, $20M+ traded a day (20-day average, known the day before).
- **Groups**: the themes of `barstore.themes` and the vendor's industries, with at least 4 such stocks.
- **In play**: at the open at least 3 members are 1.5%+ away from the last close in one direction after taking off SPY's own gap, they are at
  least 40% of the group, and the group's middle stock is 0.75%+ in that direction. Moves over 40% are left out (bad prices, buyouts).
- **Trade**: with the move, every such member in equal parts, at the open. Buys when the group is up, shorts when it is down.
- **Exits**: the same day's close (main), and the close of the 5th session. Result is measured against SPY over the same hours.
- **Story**: an article published after the last close and before 9:30 AM ET that the feed attaches to two or more of the moving members, or that
  names the group (fixed words for each theme) and gives a cause (after, as, on, amid, following), not an advert, filler or list. At most the 5 most traded members are asked. (The words were
  added after the price-only part of the test was seen, before any headline test was; the cause
  was added after a replay of Dec 30 took crypto stocks on a headline about one small company.) Checked on a random sample of group moves since 2021.
- **Tests**: 2 sides x 2 exits x (all since 2014; with a story; without a story) = 12. Pass: the lab's `judge` (t 3+, 4 of 5 periods, up and down
  markets). One average a day, so that a busy day counts once. Single stocks with the same gap but no group are shown for comparison.
- **Limits known beforehand**: the test sees the opening gap, the live page the pre-market price at 6:15 AM PT. The theme lists were written in 2026.

Whatever the result, the page shows the group, its story, the stocks and the test's numbers; the result decides how it is labelled.

## The page

Morning plan, first section, built with the 5:45 and 6:15 AM PT runs. Up to three trades a side: groups with a story (at most three stocks each, the
most traded before the open), then single stocks 3%+ away from the last close on solid news of their own. A few stocks were added to some
themes for the page (`EXTRA`). Entry at the open, stop one average daily range away, out at the same day's close. When a side has nothing, it says
so and lists the groups that moved without a story. The last list before the open is written to `news_trades_log.parquet` and scored each evening.

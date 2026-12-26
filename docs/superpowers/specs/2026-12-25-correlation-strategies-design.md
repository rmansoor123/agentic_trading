# Strategies professionals build on correlation: the test, written before any result

Industry ETFs from `barstore.macro.etfs` that trade $10M+ a day (20-session average, that day), signal at the close, entry at the next open, exit at
the close. One ETF per theme, so near-copies never pair up; pairs above 0.98 correlation are dropped as well.

- **R1 Pairs** (Gatev, Goetzmann & Rouwenhorst 2006; Do & Faff 2010), 2006 to today. Two ETFs whose daily returns correlated 0.80+ over 252 sessions. Spread =
  log A less beta x log B, beta from the same 252. At 2+ standard deviations from its 60-session mean: buy the cheap one, short the rich one, equal dollars.
  Hold 5, 10, 21 sessions. Also each leg alone against SPY.
- **R2 Stock against its ETF** (Avellaneda & Lee 2010), 2014 to today. $5+, $20M+ a day stocks, regressed on their industry's ETF over 60 sessions; the summed residual is
  fitted as mean-reverting; s-score at or under -1.25 with a mean-reversion time under 30 sessions = buy, at or over +1.25 = short, against
  equal dollars of the ETF. Hold 5 and 10 sessions, each side on its own.
- **R3 Residual momentum** (Blitz, Huij & Martens 2011), 2006 to today. ETFs ranked by their return from 252 to 21 sessions ago that SPY does not explain, over its own
  volatility. Top fifth buy, bottom fifth short, against the average ETF, 21 and 63 sessions.
- **R4 Breaking away** (the user's timeline idea), 2006 to today. Correlation with SPY over 21 sessions at least 0.30 below that over 252; moved up beyond
  beta x SPY in those 21 = buy, down = short, against the average ETF, 10 and 21 sessions.

**Pass:** lab bar on daily means (t 3, 4 of 5 periods, up and down markets) and the same sign in both halves. 15 tests (R1 3, R2 4, R3 4, R4 4). R2 trades on known
bad prices are dropped. Everything else on the page (1-day to 1-year correlation, implied correlation) is description.

# Technical indicators, written before any result

The user wants a comprehensive set (RSI, MACD and the rest). Each becomes a Screener entry, buy and mirror short, tested here with its textbook settings; none is tuned.
Page and study share `src/barstore/technicals.py`. Stocks: common, $5+, $20M+ a day.

| Setup | Buy (short is the mirror) |
|---|---|
| RSI turn | RSI 14 closes back above 30 |
| RSI divergence | lowest close of the last 5 sessions is under the lowest of the 35 before, but the lowest RSI is 5+ points higher than it was then (when it was under 35), and today closes up |
| MACD cross | MACD (12, 26, 9) crosses above its signal line while below zero |
| MACD zero line | MACD crosses above zero |
| Stochastic turn | %K (14, 3) crosses above %D (3) from under 20 |
| CCI turn | CCI 20 closes back above -100 |
| Money flow turn | MFI 14 closes back above 20 |
| Bollinger return | back inside the lower band (20, 2) after a close outside it |
| Bollinger squeeze | bands the narrowest of 126 sessions within the last 5, and today closes above the upper band |
| Strong trend starts | ADX 14 crosses above 25 with +DI above -DI |
| Aroon cross | Aroon 25 up crosses above down, up at 70 or more |
| Donchian breakout | highest close of 20 sessions, the first in 10 |
| Supertrend flip | Supertrend (10, 3) turns up |
| Ichimoku breakout | close moves above the cloud (9, 26, 52) with the conversion line above the base line |
| VWAP reclaim | first close above the 20-session volume-weighted average price after 10 below |
| Volume thrust | 3 times the usual dollars traded, up 3%+, closing in the top quarter of the day |
| Volume leads price | on-balance volume at a 60-session high while the close is 3 to 15% under its own |
| Indicators agree | at least 9 of 10 trend readings point up: RSI over 50, MACD over signal, MACD over zero, +DI over -DI, %K over 50, Supertrend up, above the cloud, Chaikin money flow over zero, above the 20-session VWAP, Aroon up over down |

18 setups x 2 sides x 3 exit plans = 108 tests, judged exactly as the moving averages (specs/2026-12-26-moving-averages-design.md): t 3, 4 of 5 periods, up and down markets, both
halves, positive as traded and against SPY, then t 2 with the same sign on 2003-2013. No rule changes after the run.

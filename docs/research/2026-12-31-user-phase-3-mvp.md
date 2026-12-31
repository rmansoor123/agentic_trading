# The user's Phase 3 MVP (2026-12-31), word for word

> after the build above can you build phase 3 MVP as given:

| # | Module | Phase 3 MVP requirements |
|---|---|---|
| 1 | Market intelligence | Identify bullish, bearish, sideways and transitional regimes using trend, breadth and volatility. |
| 2 | Sector intelligence | Identify strengthening, weakening and emerging sectors using relative performance and breadth. |
| 3 | Stock intelligence | Identify improving relative strength, momentum acceleration, accumulation proxies, volatility compression and trend transitions. |
| 4 | Wave intelligence | Identify potential short-, medium- and long-term waves before and during their formation. |
| 5 | Strategy integration | Combine existing strategy outputs. Determine where strategies agree, disagree or provide redundant information. |
| 6 | Catalyst intelligence | Incorporate available earnings, guidance, news and other relevant events with reliable timestamps. |
| 7 | Opportunity scoring | Score movement potential, direction, entry readiness, market alignment and risk separately. |
| 8 | Persona mapping | Map opportunities to appropriate trader personas and holding periods. |
| 9 | Trade planning | Generate entry triggers, invalidation levels, candidate exits, estimated costs and reward-to-risk scenarios. |
| 10 | Ranking engine | Rank candidates within each persona and opportunity type. Allow the system to abstain. |
| 11 | Leads integration | Display ranked opportunities with supporting and conflicting evidence in the existing Leads page. |
| 12 | Labs integration | Allow experimentation with strategies, filters, scoring methods, horizons and combinations. |
| 13 | Forward journal | Track all candidates, including rejected ones, without hindsight or subsequent modification. |
| 14 | Performance evaluation | Evaluate ranking quality, net expectancy, drawdown, benchmark-relative performance and signal contribution. |

## 3. Expand our Wave Intelligence concept

I want the coding agent to implement wave formation as a lifecycle, not merely a prediction that a stock will rise 30%.
Conceptual illustration of a bullish wave. Actual stock movements may skip stages, reverse or fail entirely.

- **Formation:** Compression, improving relative strength, reduced selling pressure.
- **Ignition:** Breakout, volume expansion, catalyst or structural change.
- **Expansion:** Momentum acceleration, higher highs and sustained relative strength.
- **Maturity:** Extended valuation or price, deteriorating reward-to-risk.
- **Decay:** Loss of momentum, failed support or trend reversal.

The biggest research objective is to identify stocks transitioning from formation to ignition, rather than finding them after most of the move has already occurred.

We should also research bearish waves, failed breakouts and reversals.

| Wave category | Initial research horizon |
|---|---|
| Micro wave | 1–5 trading days |
| Short-term wave | 5–20 trading days |
| Medium-term wave | 21–63 trading days |
| Long-term wave | 63–252 trading days |

These are proposed starting definitions. Wave thresholds should also account for a stock's normal volatility and its performance relative to the market.

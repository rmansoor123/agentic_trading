# A buy list beside the shorts (2026-12-25)

The home page must offer buys AND shorts. This picks the buy rule. Written before any result.

Universe: common stocks trading $20M+ a day, scored among all eligible stocks as the shorts are. The 10
strongest each day, at most 3 a sector, bought at the next open, held 5 and 21 sessions, 13 years, no trimming,
bad split prices dropped. Six rules, equal weight per family, no tuning:

1. *Earnings*: sue_yoy, beat_streak, earnings_surprise, earnings_reaction.
2. *Leaders*: momentum_12_1, momentum_6_1, rs_vs_spy_126, rs_vs_industry_63, near_52w_high.
3. *Steady leaders*: momentum_12_1, near_52w_high, trend_quality, low_atr, low_downside_vol.
4. *Earnings leaders* (O'Neil): rules 1 and 2 together.
5. *Dip in an earnings leader*: momentum_6_1, beat_streak, sue_yoy, reversal_5d, reversal_1d.
6. *Mirror of the shorts*: the seven short signals, turned round.

**Proven** = the lab bar against SPY and against the average stock. The page gets the proven rule with the highest
t against SPY. If none is proven it gets the rule with the highest t against SPY among those ahead of SPY in at
least 4 of 5 periods, labelled "not proven yet", as practice only. If there is none, the best one still
runs as practice, labelled "has not beaten the S&P". Twelve cells are tried, so t of 2 to 3 is weak evidence.

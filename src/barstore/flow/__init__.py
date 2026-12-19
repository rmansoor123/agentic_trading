"""Flow: where buying and selling pressure shows up (spec 2026-12-19-flow-design.md).

finra     FINRA Reg SHO daily short-sale volume and bi-monthly short interest (free).
pressure  daily pressure metrics from bars + FINRA tables (accumulation/distribution,
          up/down volume, close location, money flow, OBV slope, short ratios).
netbuy    signed volume: the tick rule on live trades, bulk volume classification on
          1-minute bars.
"""

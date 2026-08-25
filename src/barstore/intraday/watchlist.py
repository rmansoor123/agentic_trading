"""Intraday watchlist selection — pure, no IO.

The socket can only carry a few dozen symbols, so something has to choose them. Ranking
by the daily score makes the intraday funnel inherit whatever is wrong with the scorer;
ranking by liquidity does not, and liquidity is exactly what an intraday signal needs to
be actionable. Until the daily composite is rebuilt and validated, most-active-first is
the honest rule.
"""
from __future__ import annotations

import pandas as pd

_REQUIRED = ("ticker", "type", "market_cap", "dollar_volume", "current_price")


def select_watchlist(universe: pd.DataFrame, n: int = 25,
                     min_market_cap: float = 300e6,
                     min_dollar_volume: float = 5e6,
                     min_price: float = 5.0) -> list[str]:
    """Most-liquid common stocks clearing the floors, highest dollar volume first.

    Common stock only: ETFs are excluded outright, which is what keeps leveraged and
    inverse products (LABU, SOXS, KORU) out of a single-name intraday watchlist no matter
    how much volume they trade.
    """
    if universe is None or universe.empty:
        return []
    if any(c not in universe.columns for c in _REQUIRED):
        return []
    df = universe[universe["type"].astype(str).str.lower() == "common"]
    df = df[(df["market_cap"].fillna(0) >= min_market_cap)
            & (df["dollar_volume"].fillna(0) >= min_dollar_volume)
            & (df["current_price"].fillna(0) >= min_price)]
    return df.sort_values("dollar_volume", ascending=False)["ticker"].head(n).tolist()

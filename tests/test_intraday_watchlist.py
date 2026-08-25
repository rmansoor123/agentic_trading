"""Watchlist gating — the intraday funnel must not inherit the daily scorer's defects.

On 2026-08-24 the live watchlist contained LABU and KORU (both 3x leveraged ETFs) and
five names under $5M/day, because the seed took the top 25 BUYs by absolute ensemble
score with no liquidity or instrument-type filter.
"""
import pandas as pd

from barstore.intraday.watchlist import select_watchlist

_UNIVERSE = pd.DataFrame([
    # ticker, type,     market_cap, dollar_volume, price
    ("LIQA", "common",  5_000e6,  900e6, 120.0),
    ("LIQB", "common",  3_000e6,  400e6,  80.0),
    ("LIQC", "common",  1_000e6,  120e6,  45.0),
    ("LEVR", "ETF",         0.0, 3_000e6, 300.0),   # leveraged ETF: huge volume, must not win
    ("PLAIN", "ETF",  20_000e6,  800e6, 500.0),     # plain ETF: still excluded (common only)
    ("SMALL", "common",   100e6,   50e6,  12.0),    # below market-cap floor
    ("THIN", "common",  2_000e6,     1e6,  30.0),   # below liquidity floor
    ("PENNY", "common", 1_500e6,   80e6,   2.0),    # below price floor
], columns=["ticker", "type", "market_cap", "dollar_volume", "current_price"])


class TestSelectWatchlist:
    def _sel(self, n=10, **kw):
        return select_watchlist(_UNIVERSE, n=n, **kw)

    def test_excludes_etfs_including_leveraged_ones(self):
        picked = self._sel()
        assert "LEVR" not in picked and "PLAIN" not in picked

    def test_excludes_below_market_cap_floor(self):
        assert "SMALL" not in self._sel(min_market_cap=300e6)

    def test_excludes_below_liquidity_floor(self):
        assert "THIN" not in self._sel(min_dollar_volume=5e6)

    def test_excludes_below_price_floor(self):
        assert "PENNY" not in self._sel(min_price=5.0)

    def test_ranks_by_dollar_volume_descending(self):
        assert self._sel() == ["LIQA", "LIQB", "LIQC"]

    def test_respects_n(self):
        assert self._sel(n=2) == ["LIQA", "LIQB"]

    def test_empty_universe_returns_empty_list(self):
        assert select_watchlist(_UNIVERSE.iloc[0:0], n=5) == []

    def test_missing_columns_do_not_raise(self):
        df = pd.DataFrame({"ticker": ["A"], "type": ["common"]})
        assert select_watchlist(df, n=5) == []

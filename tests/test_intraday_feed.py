"""Intraday feed: Tick, ReplayFeed, bars_to_ticks, and LiveFeed message parsing."""
import asyncio

import pandas as pd

from barstore.intraday.feed import Tick, ReplayFeed, bars_to_ticks, LiveFeed


def _collect(feed):
    async def go():
        return [t async for t in feed.stream()]
    return asyncio.run(go())


def test_replayfeed_yields_ticks_in_order():
    ticks = [Tick("AAA", 1.0, 10.0, 100), Tick("AAA", 2.0, 11.0, 50)]
    out = _collect(ReplayFeed(ticks, speed=0))
    assert [t.price for t in out] == [10.0, 11.0]


def test_bars_to_ticks_expands_ohlc():
    bars = pd.DataFrame([{"ticker": "AAA", "date": "2020-01-02", "open": 10, "high": 12,
                          "low": 9, "close": 11, "volume": 400}])
    ticks = bars_to_ticks(bars, "2020-01-02")
    assert [t.price for t in ticks] == [10.0, 12.0, 9.0, 11.0]     # o, h, l, c
    assert all(t.ticker == "AAA" for t in ticks)
    assert sum(t.volume for t in ticks) == 400.0                  # volume split across the 4


def test_livefeed_parse_message_maps_fields():
    t = LiveFeed.parse_message('{"s":"AAPL","p":187.4,"v":100,"t":1690000000000}')
    assert t.ticker == "AAPL" and t.price == 187.4 and t.volume == 100.0 and t.ts == 1690000000.0


def test_livefeed_parse_message_ignores_non_trade():
    assert LiveFeed.parse_message('{"status_code":200,"message":"Authorized"}') is None
    assert LiveFeed.parse_message("not json") is None


def test_livefeed_resubscribe_updates_open_socket_and_symbol_list():
    import asyncio
    import json as _json
    from barstore.intraday.feed import LiveFeed

    class FakeWS:
        def __init__(self):
            self.sent = []

        async def send(self, m):
            self.sent.append(_json.loads(m))

    f = LiveFeed("tok", ["AAPL", "MSFT"])
    asyncio.run(f.resubscribe(add=["NVDA"], remove=["MSFT"]))    # no socket yet: list only
    assert f.symbols == ["AAPL", "NVDA"]
    f._ws = FakeWS()
    asyncio.run(f.resubscribe(add=["TSLA", "AAPL"], remove=["NVDA"]))
    assert f.symbols == ["AAPL", "TSLA"]
    assert f._ws.sent == [{"action": "unsubscribe", "symbols": "NVDA"},
                          {"action": "subscribe", "symbols": "TSLA"}]

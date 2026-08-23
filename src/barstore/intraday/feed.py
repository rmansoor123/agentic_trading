"""Intraday tick feed — one interface, two backends (replay for off-hours, live WS)."""
from __future__ import annotations

import asyncio
import datetime as _dt
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd

_SESSION_START_UTC = 13.5 * 3600      # ~09:30 ET expressed as seconds into the UTC day
_SESSION_LEN = 6.5 * 3600             # 6.5h regular session


@dataclass
class Tick:
    ticker: str
    ts: float                          # epoch seconds
    price: float
    volume: float


class IntradayFeed(ABC):
    @abstractmethod
    async def stream(self):
        """Async-yield Tick objects."""
        raise NotImplementedError
        yield  # pragma: no cover


class ReplayFeed(IntradayFeed):
    """Replays a fixed tick list, optionally pacing by (dt / speed). speed<=0 -> no sleep."""

    def __init__(self, ticks: list[Tick], speed: float = 60.0):
        self.ticks = ticks
        self.speed = speed

    async def stream(self):
        prev = None
        for t in self.ticks:
            if self.speed and self.speed > 0 and prev is not None:
                dt = (t.ts - prev.ts) / self.speed
                if dt > 0:
                    await asyncio.sleep(dt)
            prev = t
            yield t


def bars_to_ticks(bars: pd.DataFrame, session_date: str | None = None) -> list[Tick]:
    """Expand daily OHLC bars into a synthetic intraday tick sequence (open, high, low,
    close spread across the session) so ReplayFeed can drive the pipeline off-hours."""
    ticks: list[Tick] = []
    for _, r in bars.iterrows():
        d = _dt.date.fromisoformat(str(session_date or r["date"]))
        base = _dt.datetime(d.year, d.month, d.day, tzinfo=_dt.timezone.utc).timestamp() + _SESSION_START_UTC
        v = float(r["volume"]) / 4.0
        for frac, price in [(0.0, r["open"]), (0.33, r["high"]), (0.66, r["low"]), (1.0, r["close"])]:
            ticks.append(Tick(str(r["ticker"]), base + frac * _SESSION_LEN, float(price), v))
    ticks.sort(key=lambda t: t.ts)     # globally time-ordered (single row stays o,h,l,c)
    return ticks


class LiveFeed(IntradayFeed):
    """EODHD real-time WebSocket. The socket only carries data during market hours; the
    message parsing is unit-tested, the live socket is verified in a weekday session."""

    def __init__(self, api_token: str, symbols: list[str],
                 url: str = "wss://ws.eodhistoricaldata.com/ws/us"):
        self.api_token = api_token
        self.symbols = symbols
        self.url = f"{url}?api_token={api_token}"

    @staticmethod
    def parse_message(raw: str) -> Tick | None:
        try:
            m = json.loads(raw)
        except (ValueError, TypeError):
            return None
        if "p" not in m or "s" not in m:      # not a trade tick (status/ack/etc.)
            return None
        return Tick(str(m["s"]), float(m.get("t", 0)) / 1000.0,
                    float(m["p"]), float(m.get("v", 0) or 0))

    async def stream(self):
        import websockets                      # local import: only needed for live mode
        backoff = 1.0
        while True:
            try:
                async with websockets.connect(self.url) as ws:
                    await ws.send(json.dumps({"action": "subscribe", "symbols": ",".join(self.symbols)}))
                    backoff = 1.0
                    async for raw in ws:
                        t = self.parse_message(raw)
                        if t is not None:
                            yield t
            except Exception:                  # noqa: BLE001 — reconnect on any socket error
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30.0)

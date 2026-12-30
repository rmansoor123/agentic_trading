import datetime as dt
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from demo_data import generate_demo_store                  # noqa: E402
from live_quotes import KEEP, LiveQuotes, phase            # noqa: E402
from market_service import MarketService                   # noqa: E402
from test_market_service import CFG, HOLDINGS              # noqa: E402
from barstore.market_calendar import ET                    # noqa: E402

MOVE = {"AAPL": 0.02, "NVDA": -0.03, "XOM": 0.01, "JPM": 0.0, "SPY": 0.001}


class FakeSchwab:
    """Previous closes from the store; `last` moves by MOVE, the regular session's price by half of it."""

    def __init__(self, prev, at):
        self.prev, self.at, self.calls, self.error, self.stale = prev, at, 0, None, set()

    def get(self, path, params):
        self.calls += 1
        if self.error:
            raise self.error
        assert path == "quotes"
        out = {}
        for s in params["symbols"].split(","):
            if s in self.prev:
                p, m = self.prev[s], MOVE.get(s, 0.0)
                at = self.at - dt.timedelta(days=5) if s in self.stale else self.at
                out[s] = {"quote": {"lastPrice": p * (1 + m), "closePrice": p, "tradeTime": at.timestamp() * 1000}, "regular": {"regularMarketLastPrice": p * (1 + m / 2)}}
        return out


@pytest.fixture
def setup(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    s = MarketService(str(tmp_path), config=CFG)
    last = s._session_dates()[-1]
    s.save_holdings(HOLDINGS, last)
    s.precompute()
    day = pd.Timestamp(last) + pd.offsets.BDay(1)
    now = dt.datetime(day.year, day.month, day.day, 11, 0, tzinfo=ET)
    bars = pd.read_parquet(os.path.join(str(tmp_path), "bars.parquet"))
    fake = FakeSchwab(bars[bars["date"].astype(str) == last].set_index("ticker")["close"].to_dict() | {"SPY": 500.0}, now)      # the demo store keeps SPY apart from the bars
    s.quotes = LiveQuotes(fake)
    return s, fake, now, last


def test_live_day_is_the_next_day_on_live_prices(setup, monkeypatch):
    s, fake, now, last = setup
    monkeypatch.setattr("market_service.phase", lambda n: "open")
    w = s.live(now=now)
    assert w["live"]["on"] and w["date"] == now.date().isoformat() > last and w["spy_ret"] == pytest.approx(0.001)
    ret = {m["ticker"]: m["ret"] for m in w["best"] + w["worst"]}
    assert ret["AAPL"] == pytest.approx(0.02) and ret["NVDA"] == pytest.approx(-0.03)
    before = s._table("stocks"); before = before[before["date"] == last].set_index("ticker")
    drift = before["weight"] * (1 + before["ret"])
    lead = w["leaders"][0]
    assert lead["ticker"] == "AAPL" and lead["contrib"] == pytest.approx(0.02 * drift["AAPL"] / drift.sum())
    assert sum(x["contrib"] for x in w["sectors"]) == pytest.approx(w["est_ret"])


def test_regular_price_counts_after_the_bell_and_for_an_earlier_day(setup, monkeypatch):
    s, fake, now, last = setup
    monkeypatch.setattr("market_service.phase", lambda n: "after")
    assert s.live(now=now)["spy_ret"] == pytest.approx(0.0005)
    monkeypatch.setattr("market_service.phase", lambda n: "before")          # past midnight, the day still not stored
    w = s.live(now=now + dt.timedelta(hours=15))
    assert w["spy_ret"] == pytest.approx(0.0005) and w["live"]["phase"] == "after"


def test_a_stock_without_a_trade_today_is_not_ranked(setup, monkeypatch):
    s, fake, now, last = setup
    monkeypatch.setattr("market_service.phase", lambda n: "open")
    fake.stale = {"NVDA"}
    w = s.live(now=now)
    assert w["live"]["traded"] == 3 and "NVDA" not in {m["ticker"] for m in w["best"] + w["worst"] + w["laggards"]}


def test_previous_close_still_showing_the_day_before_is_replaced(setup, monkeypatch):
    s, fake, now, last = setup
    monkeypatch.setattr("market_service.phase", lambda n: "open")
    get = fake.get

    def stale(path, params):
        out = get(path, params)
        for v in out.values():
            v["quote"]["closePrice"] *= 0.9
        return out
    fake.get = stale
    w = s.live(now=now)
    assert {m["ticker"]: m["ret"] for m in w["best"] + w["worst"]}["AAPL"] == pytest.approx(0.02)


def test_falls_back_to_the_last_close_and_says_why(setup):
    s, fake, now, last = setup
    fake.at = dt.datetime.fromisoformat(last + "T15:00:00").replace(tzinfo=ET)
    w = s.live(now=now)
    assert not w["live"]["on"] and w["date"] == last and w["spy_ret"] == pytest.approx(s.window("1D")["spy_ret"])

    class SchwabAuthError(RuntimeError):
        pass
    fake.error = SchwabAuthError("secret detail")
    s.quotes = LiveQuotes(fake)
    calls = fake.calls
    w = s.live(now=now)
    assert w["date"] == last and "login has expired" in w["live"]["why"] and "secret" not in str(w["live"])
    s.live(now=now)
    assert fake.calls == calls + 1                         # no hammering after a failure


def test_quotes_are_shared_for_a_while(setup):
    s, fake, now, last = setup
    clock = [1000.0]
    q = LiveQuotes(fake, clock=lambda: clock[0])
    q.get(["AAPL", "XOM"], ""); q.get(["AAPL"], "")
    assert fake.calls == 1
    clock[0] += KEEP + 1
    q.get(["AAPL"], "")
    assert fake.calls == 2


def test_phase_of_the_day():
    at = lambda h, m, d=30: phase(dt.datetime(2026, 12, d, h, m, tzinfo=ET))      # noqa: E731
    assert [at(8, 0), at(9, 30), at(15, 59), at(16, 0)] == ["before", "open", "open", "after"]
    assert at(12, 0, 25) == "closed"

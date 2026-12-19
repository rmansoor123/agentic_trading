import datetime as dt
from zoneinfo import ZoneInfo

import pandas as pd

from barstore.intraday.budget import BudgetGuard, Pace
from barstore.intraday import poller

ET = ZoneInfo("America/New_York")
DAY = dt.date(2026, 12, 17)


def _et(hh, mm, ss=0):
    return dt.datetime(2026, 12, 17, hh, mm, ss, tzinfo=ET)


def test_round_times_cover_the_session_every_5_minutes_plus_closing_round():
    rt = poller.round_times(DAY)
    assert rt[0] == _et(9, 30) and rt[-2] == _et(16, 0) and rt[-1] == _et(16, 20)
    assert len(rt) == 79 + 1


def test_next_round_normal_slow_and_done():
    assert poller.next_round(_et(6, 25)) == _et(9, 30)              # launched before the open
    assert poller.next_round(_et(10, 1)) == _et(10, 5)
    assert poller.next_round(_et(10, 5, 10)) == _et(10, 5)          # just started: still due
    assert poller.next_round(_et(10, 1), pace=Pace.SLOW) == _et(10, 15)
    assert poller.next_round(_et(16, 1), pace=Pace.SLOW) == _et(16, 20)
    assert poller.next_round(_et(16, 21)) is None


def test_next_round_never_repeats_a_slot_just_run():
    # a round takes ~6 s; within the 30 s grace the slot just run must not be due again
    assert poller.next_round(_et(9, 35, 8), after=_et(9, 35)) == _et(9, 40)
    assert poller.next_round(_et(9, 35, 8)) == _et(9, 35)             # without `after`: still due


class _Resp:
    def __init__(self, payload, status=200):
        self.payload, self.status = payload, status

    def raise_for_status(self):
        if self.status != 200:
            raise RuntimeError(self.status)

    def json(self):
        return self.payload


class _Session:
    def __init__(self, fail_first=()):
        self.calls = []
        self.fail_first = set(fail_first)

    def get(self, url, params=None, timeout=None):
        first = url.rsplit("/", 1)[1]
        syms = [first] + (params.get("s", "").split(",") if params.get("s") else [])
        self.calls.append(syms)
        if first in self.fail_first:
            self.fail_first.discard(first)
            return _Resp(None, status=500)
        rows = [{"code": s, "timestamp": 1, "close": 10, "previousClose": 9, "volume": 1}
                for s in syms]
        return _Resp(rows if len(rows) > 1 else rows[0])


def test_fetch_round_batches_counts_calls_and_maps_share_classes(monkeypatch):
    monkeypatch.setattr(poller.time, "sleep", lambda s: None)
    s = _Session(fail_first={"C.US"})
    tickers = ["A", "B", "C", "BRK.B", "E"]
    q, calls, failed = poller.fetch_round(s, "tok", tickers, batch_size=2)
    assert s.calls[0] == ["A.US", "B.US"] and s.calls[-1] == ["E.US"]
    assert calls == 2 + 2 + 2 + 1                 # the failed C batch was retried once
    assert failed == [] and sorted(q["ticker"]) == sorted(tickers)


def test_holiday_detected_only_after_catch_up_time():
    stale = pd.DataFrame({"ticker": ["SPY"], "ts": [_et(15, 59).timestamp() - 86400]})
    fresh = pd.DataFrame({"ticker": ["SPY"], "ts": [_et(9, 40).timestamp()]})
    assert poller.is_holiday(stale, _et(9, 40)) is False
    assert poller.is_holiday(stale, _et(9, 55)) is True
    assert poller.is_holiday(fresh, _et(9, 55)) is False


def test_guard_pace_stops_before_a_round_would_cross_the_line():
    g = BudgetGuard(80_000, 90_000)
    assert poller.guard_pace(g, 70_000, 530) is Pace.NORMAL
    assert poller.guard_pace(g, 85_000, 530) is Pace.SLOW
    assert poller.guard_pace(g, 89_600, 530) is Pace.STOP

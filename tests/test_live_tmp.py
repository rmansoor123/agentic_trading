import datetime as dt
import os
from zoneinfo import ZoneInfo

from barstore.intraday import live_tmp
from barstore.intraday.feed import Tick

ET = ZoneInfo("America/New_York")


def _et(y, m, d, hh, mm=0):
    return dt.datetime(y, m, d, hh, mm, tzinfo=ET)


def test_purge_keeps_today_until_post_market_close():
    names = ["2026-12-16", "2026-12-17", "notes", "2026-12-18"]
    assert live_tmp.dirs_to_purge(names, _et(2026, 12, 17, 19, 59)) == ["2026-12-16"]
    assert live_tmp.dirs_to_purge(names, _et(2026, 12, 17, 20, 0)) == ["2026-12-16", "2026-12-17"]


def test_purge_uses_the_et_date_not_utc():
    # 22:30 ET on Dec 17 is already Dec 18 in UTC; today is still Dec 17 in New York
    now_utc = _et(2026, 12, 17, 18, 30).astimezone(dt.timezone.utc)
    assert live_tmp.dirs_to_purge(["2026-12-17"], now_utc) == []


def test_purge_removes_directories(tmp_path):
    for d in ("2026-12-15", "2026-12-17"):
        os.makedirs(tmp_path / "live_tmp" / d / "ticks")
    gone = live_tmp.purge(str(tmp_path), _et(2026, 12, 17, 12))
    assert gone == ["2026-12-15"]
    assert sorted(os.listdir(tmp_path / "live_tmp")) == ["2026-12-17"]


def test_spill_flushes_and_reloads_in_time_order(tmp_path):
    clock = iter(range(0, 1000, 1)).__next__
    spill = live_tmp.TickSpill(str(tmp_path), flush_seconds=1e9, max_buffer=2, clock=clock)
    ts = _et(2026, 12, 17, 9, 31).timestamp()
    spill.add(Tick("AAPL", ts + 2, 101.0, 10))
    spill.add(Tick("AAPL", ts + 1, 100.0, 5))          # buffer full -> flush
    spill.add(Tick("MSFT", ts + 3, 50.0, 1, "extended-hours"))
    spill.flush()
    df = spill.load("2026-12-17")
    assert list(df["price"]) == [100.0, 101.0, 50.0]
    assert df.iloc[2]["market_state"] == "extended-hours"

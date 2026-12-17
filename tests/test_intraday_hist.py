import json

import pandas as pd

import ingest_intraday_hist as ih
from barstore.intraday import history as hs
from barstore.intraday.budget import BudgetGuard

DAY = 86400


def test_windows_cover_the_range_without_overlap():
    w = hs.windows(0, 300 * DAY, days=118)
    assert w[0] == (0, 118 * DAY) and w[1][0] == 118 * DAY + 1 and w[-1][1] == 300 * DAY
    assert len(w) == 3
    assert hs.windows(10, 10) == []


def test_normalize_and_merge_dedupes_on_timestamp(tmp_path):
    st = hs.HistoryStore(str(tmp_path))
    a = hs.normalize([{"timestamp": 60, "datetime": "x", "open": 1, "high": 1, "low": 1,
                       "close": 1, "volume": 10}])
    b = hs.normalize([{"timestamp": 60, "datetime": "x", "open": 2, "high": 2, "low": 2,
                       "close": 2, "volume": 20},
                      {"timestamp": 120, "datetime": "y", "open": 3, "high": 3, "low": 3,
                       "close": 3, "volume": "NA"}])
    assert st.merge_save("AAA", a) == 1 and st.merge_save("AAA", b) == 1
    df = st.load("AAA")
    assert list(df["timestamp"]) == [60, 120] and df.iloc[0]["close"] == 2.0
    assert st.last_ts("AAA") == 120


class _Fetch:
    """Fails one window once; the first window of NEW is before its listing (empty)."""
    def __init__(self, fail=None):
        self.calls, self.fail = [], fail

    def __call__(self, t, a, b):
        self.calls.append((t, a))
        if (t, a) == self.fail:
            self.fail = None
            return None
        if t == "NEW" and a == 0:
            return []
        return [{"timestamp": a + 60, "open": 1, "high": 1, "low": 1, "close": 1, "volume": 1}]


def test_backfill_is_resumable_and_marks_empty_windows_done(tmp_path):
    st = hs.HistoryStore(str(tmp_path))
    now = 200 * DAY
    years = 200 / 365.25
    f = _Fetch(fail=("AAA", 118 * DAY + 1))
    g = BudgetGuard(80_000, 90_000)
    s = ih.backfill(st, f, ["AAA", "NEW"], years, g, usage=lambda: 0, now=now)
    assert s["windows"] == 3                                  # 2 for NEW, 1 for AAA (1 failed)
    f2 = _Fetch()
    ih.backfill(st, f2, ["AAA", "NEW"], years, g, usage=lambda: 0, now=now + 999 * DAY)
    assert f2.calls == [("AAA", 118 * DAY + 1)]               # only the failed window; anchor kept
    ck = json.load(open(tmp_path / "_checkpoint.json"))
    assert ck["anchor"]["to"] == now


def test_backfill_stops_before_crossing_the_budget(tmp_path):
    st = hs.HistoryStore(str(tmp_path))
    f = _Fetch()
    s = ih.backfill(st, f, ["AAA"], 1.0, BudgetGuard(80_000, 90_000), usage=lambda: 89_990,
                    now=400 * DAY)
    assert f.calls == [] and s["stopped"].startswith("budget")


def test_topup_fetches_from_last_bar(tmp_path):
    st = hs.HistoryStore(str(tmp_path))
    st.save_checkpoint({"anchor": {"from": 0, "to": 10 * DAY}})
    st.merge_save("AAA", hs.normalize([{"timestamp": 12 * DAY, "close": 1, "volume": 1}]))
    f = _Fetch()
    ih.topup(st, f, ["AAA", "BBB"], BudgetGuard(), usage=lambda: 0, now=13 * DAY)
    assert ("AAA", 12 * DAY + 60) in f.calls and ("BBB", 10 * DAY + 60) in f.calls

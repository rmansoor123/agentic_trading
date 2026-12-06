import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from demo_data import generate_demo_store     # noqa: E402
from ideas_service import IdeasService, DEFAULT_BUCKETS   # noqa: E402
from service import BadRequest                  # noqa: E402


@pytest.fixture
def svc(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    return IdeasService(str(tmp_path))


def _session(svc, back=0):
    return svc._sessions()[-1 - back]


def test_default_buckets_are_seeded_in_order(svc):
    assert [b["name"] for b in svc.buckets()] == DEFAULT_BUCKETS


def test_add_bucket_appends_and_rejects_duplicates(svc):
    svc.add_bucket("Earnings")
    assert svc.buckets()[-1]["name"] == "Earnings"
    with pytest.raises(BadRequest):
        svc.add_bucket("earnings")


def test_add_idea_resolves_entry_and_stamps_outcomes(svc):
    d = _session(svc, back=12)
    idea = svc.add_idea("aapl", "long", "Trending", note="breakout",
                        logged_at=pd.Timestamp(f"{d} 15:00", tz="America/New_York"))
    assert idea["ticker"] == "AAPL" and idea["entry_date"] == d and idea["entry_basis"] == "close"
    assert idea["entry_px"] > 0
    for k in (1, 2, 3, 5, 10):
        assert idea[f"ret_{k}d"] is not None and idea[f"spy_{k}d"] is not None


def test_short_idea_returns_are_signed(svc):
    d = _session(svc, back=5)
    at = pd.Timestamp(f"{d} 15:00", tz="America/New_York")
    lng = svc.add_idea("MSFT", "long", "Trending", logged_at=at)
    sht = svc.add_idea("MSFT", "short", "Put Options", logged_at=at)
    assert sht["ret_1d"] == pytest.approx(-lng["ret_1d"])


def test_add_idea_validates_input(svc):
    with pytest.raises(BadRequest):
        svc.add_idea("NOPE", "long", "Trending")             # no bars
    with pytest.raises(BadRequest):
        svc.add_idea("AAPL", "sideways", "Trending")
    with pytest.raises(BadRequest):
        svc.add_idea("AAPL", "long", "Not a bucket")


def test_recent_idea_has_pending_checkpoints(svc):
    d = _session(svc)
    idea = svc.add_idea("NVDA", "long", "IPOs", logged_at=pd.Timestamp(f"{d} 16:30", tz="America/New_York"))
    assert idea["entry_px"] > 0 and idea["ret_1d"] is None


def test_import_is_idempotent_on_source_key(svc):
    d = _session(svc, back=20)
    rows = [{"ticker": "AAPL", "direction": "long", "bucket": "Trending", "entry_date": d,
             "entry_basis": "close", "note": "", "source_key": f"xl|{d}|Trending|AAPL"}]
    assert svc.import_ideas(rows, source="excel") == 1
    assert svc.import_ideas(rows, source="excel") == 0
    assert len(svc.list_ideas()) == 1


def test_delete_idea(svc):
    idea = svc.add_idea("AAPL", "long", "Trending")
    svc.delete_idea(idea["id"])
    assert svc.list_ideas() == []
    with pytest.raises(BadRequest):
        svc.delete_idea(idea["id"])


def test_list_ideas_filters_and_sorts_newest_first(svc):
    a = svc.add_idea("AAPL", "long", "Trending",
                     logged_at=pd.Timestamp(f"{_session(svc, 9)} 15:00", tz="America/New_York"))
    b = svc.add_idea("XOM", "short", "Put Options",
                     logged_at=pd.Timestamp(f"{_session(svc, 3)} 15:00", tz="America/New_York"))
    assert [i["id"] for i in svc.list_ideas()] == [b["id"], a["id"]]
    assert [i["id"] for i in svc.list_ideas(bucket="Put Options")] == [b["id"]]
    assert [i["id"] for i in svc.list_ideas(direction="long")] == [a["id"]]


def test_scorecard_and_first_mention_view(svc):
    for back in (15, 14):                                   # AAPL listed two days running
        svc.add_idea("AAPL", "long", "Trending",
                     logged_at=pd.Timestamp(f"{_session(svc, back)} 15:00", tz="America/New_York"))
    sc = svc.scorecard()
    trend = [r for r in sc["rows"] if r["bucket"] == "Trending" and r["checkpoint"] == 1][0]
    assert trend["n"] == 2
    first = svc.scorecard(first_only=True)
    trend1 = [r for r in first["rows"] if r["bucket"] == "Trending" and r["checkpoint"] == 1][0]
    assert trend1["n"] == 1
    assert sc["checkpoints"] == [1, 2, 3, 5, 10]
    assert [b for b in sc["buckets"]][:2] == ["All buckets", DEFAULT_BUCKETS[0]]


def test_stamp_outcomes_restamps_every_idea(svc):
    svc.add_idea("AAPL", "long", "Trending",
                 logged_at=pd.Timestamp(f"{_session(svc, 8)} 15:00", tz="America/New_York"))
    assert svc.stamp_outcomes() == 1


def test_idea_logged_before_a_ticker_trades_enters_at_its_first_open(svc):
    # import with an entry date earlier than the store's first bar
    first = svc._sessions()[0]
    early = (pd.Timestamp(first) - pd.Timedelta(days=10)).strftime("%Y-%m-%d")
    svc.import_ideas([{"ticker": "AAPL", "direction": "long", "bucket": "IPOs",
                       "entry_date": early, "entry_basis": "close", "source_key": "k1"}],
                     source="excel")
    svc.stamp_outcomes()
    idea = svc.list_ideas()[0]
    assert idea["entry_date"] == early and idea["entered_date"] == first
    assert idea["entry_px"] > 0 and idea["spy_1d"] is not None

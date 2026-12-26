import datetime as dt
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest
from barstore import job_status, news_store as S
from barstore.adapters.eodhd import EODHDAdapter

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import collect_news as C                                           # noqa: E402

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 28, 14, tzinfo=UTC)


def _r(title="Oil jumps", link="https://x/1", tags=("market",)):
    return {"title": title, "link": link, "at": "2026-12-28T13:00:00+00:00", "source": "CNBC", "tags": list(tags)}


def test_each_headline_once_and_new_tags_join(tmp_path):
    d = str(tmp_path)
    assert S.save(d, [_r(), _r()], NOW) == 1 and S.save(d, [_r()], NOW + dt.timedelta(hours=1)) == 0
    assert S.save(d, [_r(tags=("market", "sector:Energy"))], NOW + dt.timedelta(hours=2)) == 1
    assert S.save(d, [_r("Oil jumps 5%")], NOW + dt.timedelta(hours=3)) == 1
    out = S.load(d)
    assert out["title"].tolist() == ["Oil jumps", "Oil jumps 5%"]
    assert out["tags"][0] == ["market", "sector:Energy"] and out["seen_at"][0].startswith("2026-12-28T14:00")
    assert S.load(d, since="2026-12-29").empty and len(S.load(d, "2026-12-28", "2026-12-28")) == 2


def test_not_repeated_in_the_next_month(tmp_path):
    d = str(tmp_path)
    S.save(d, [_r()], NOW)
    assert S.save(d, [_r(), _r("New", "https://x/2")], dt.datetime(2027, 1, 1, 1, tzinfo=UTC)) == 1
    assert sorted(os.listdir(tmp_path / "news")) == [".lock", "2026-12.jsonl", "2027-01.jsonl"] and len(S.load(d)) == 2


def test_a_line_cut_short_costs_only_itself(tmp_path):
    d = str(tmp_path)
    S.save(d, [_r()], NOW)
    with open(tmp_path / "news" / "2026-12.jsonl", "a") as f:
        f.write('{"title": "half')
    S.save(d, [_r("Second", "https://x/2")], NOW)
    assert S.load(d)["title"].tolist() == ["Oil jumps", "Second"]


def test_jobs_saving_at_once_lose_nothing(tmp_path):
    d = str(tmp_path)
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda i: S.save(d, [_r(f"t{i}", f"https://x/{i}"), _r()], NOW), range(40)))
    assert len(S.load(d)) == 41


def test_stock_news_is_kept_as_it_is_fetched(tmp_path):
    class Reply:
        status_code = 200

        def raise_for_status(self): pass

        def json(self): return [{"date": "2026-12-28T12:00:00+00:00", "title": "Oracle wins", "link": "https://y/1", "symbols": ["ORCL.US"], "sentiment": {"polarity": 0.9}, "content": "long"}]
    a = EODHDAdapter("k", http_get=lambda *x, **k: Reply())
    plain = a.fetch_news("ORCL", "2026-12-28")
    a.news_sink = S.stock_sink(str(tmp_path))
    assert a.fetch_news("ORCL", "2026-12-28") == plain == [{"date": "2026-12-28T12:00:00+00:00", "title": "Oracle wins", "link": "https://y/1"}]
    r = S.load(str(tmp_path)).iloc[0]
    assert r["tags"] == ["stock:ORCL"] and r["symbols"] == ["ORCL.US"] and r["polarity"] == 0.9
    a.news_sink = S.stock_sink("/dev/null/none")                    # cannot save: the job goes on
    assert a.fetch_news("ORCL", "2026-12-28") == plain


def test_collector_tags_every_feed_and_reports(tmp_path):
    d = str(tmp_path)
    out = C.run(d, get=lambda f: None if "oilprice" in f[1] else [{"title": f[1], "link": f[1], "at": NOW.isoformat(), "source": f[0]}], now=NOW)
    assert out["answered"] == out["feeds"] - 1 == out["new"] and out["silent"] == ["https://oilprice.com/rss/main"]
    tags = {t for x in S.load(d)["tags"] for t in x}
    assert {"market", "world", "sector:Energy", "sector:Utilities"} <= tags
    row = lambda now: next(r for r in job_status.report(d, now)["jobs"] if r["job"] == "News headlines")   # noqa: E731
    assert row(NOW)["state"] == "ok" and row(NOW + dt.timedelta(hours=4))["state"] == "problem"

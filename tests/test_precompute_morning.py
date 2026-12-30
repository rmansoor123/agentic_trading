import datetime as dt
import json
import os

import pandas as pd
import precompute_morning as pm
import pytest
from barstore import briefing as B
from barstore.briefing import ET

NOW = dt.datetime(2026, 12, 28, 8, 45, tzinfo=ET)
SINCE = dt.datetime(2026, 12, 24, 13, tzinfo=ET)


def _q(rows):
    return pd.DataFrame(rows, columns=["ticker", "last", "eth_price", "eth_time", "eth_volume", "bid", "ask"]).set_index("ticker")


def test_a_late_reported_trade_far_from_the_market_is_not_a_move():
    t = NOW.timestamp()
    q = _q([["AON", 328.8, 304.61, t, 6e4, 322.39, 330], ["IEX", 231.42, 217.26, t, 6e4, 216, 232.2],
            ["UUUU", 6.75, 7.0, t, 3e6, 6.98, 7.0], ["JUMP", 10, 15, t, 1e6, 14.2, 15.4], ["OLD", 10, 12, 1.0, 1e6, 12, 12.1]])
    assert sorted(pm.early_prices(q, SINCE, q["last"]).index) == ["JUMP", "UUUU"]
    now = B.price_now(q.reset_index(), SINCE.timestamp())
    assert now["AON"] == 328.8 and now["UUUU"] == 7.0          # the briefing's own prices too


class Adapter:
    def fetch_news(self, t, start, limit):
        if t == "BAD":
            raise ConnectionError("api_token=SECRET")
        return [{"date": "2026-12-28T11:00:00", "title": "Good Corp raises full-year guidance", "link": "https://x"},
                {"date": "2026-12-20T11:00:00", "title": "Good Corp to be acquired", "link": "https://old"}]


def _uni(rows):
    return pd.DataFrame(rows, columns=["ticker", "close", "name", "sector", "market_cap"]).set_index("ticker")


def test_movers_need_a_real_move_on_real_trading(caplog):
    u = _uni([["GOOD", 100, "Good Corp", "Tech", 1e9], ["THIN", 100, "Thin", "Tech", 1e9], ["FLAT", 100, "Flat", "Tech", 1e9],
              ["GIANT", 100, "Giant", "Tech", 1e12], ["BAD", 100, "Bad", "Tech", 1e9]])
    early = pd.Series({"GOOD": 110.0, "THIN": 110.0, "FLAT": 102.0, "GIANT": 98.0, "BAD": 90.0})
    q = pd.DataFrame({"eth_volume": [1e5, 10, 1e5, 1e5, 1e5]}, index=early.index)
    out = pm.movers_section(Adapter(), u, q, early, SINCE)
    assert [r["ticker"] for r in out["up"]] == ["GOOD"] and [r["ticker"] for r in out["down"]] == ["BAD", "GIANT"]
    assert out["up"][0]["label"] == "Earnings or guidance" and out["up"][0]["headline"]["link"] == "https://x"
    assert out["down"][0]["label"] == "News feed unavailable" and "SECRET" not in caplog.text


@pytest.fixture
def stubbed(tmp_path, monkeypatch):
    pd.DataFrame({"date": ["2026-12-24"]}).to_parquet(tmp_path / "benchmark.parquet")
    monkeypatch.setattr(pm.T, "universe", lambda *a: _uni([["GOOD", 100, "Good Corp", "Tech", 1e9]]))
    monkeypatch.setattr(pm, "quotes", lambda *a: _q([["GOOD", 100, 110, NOW.timestamp(), 1e5, 109.9, 110.1]]))
    monkeypatch.setattr(pm, "macro_section", lambda *a: {"score": 0.5})
    monkeypatch.setattr(pm, "company_cds_section", lambda *a: {"rows": []})
    monkeypatch.setattr(pm, "industries_section", lambda *a: {"industries": []})
    monkeypatch.setattr(pm, "news_trades_section", lambda *a: {"buys": [], "shorts": []})
    monkeypatch.setattr(pm, "trending_section", lambda *a: {"rows": [], "industries": a[5]})
    monkeypatch.setattr(pm, "correlation_section", lambda *a: {"industries": []})
    monkeypatch.setattr(pm, "board_section", lambda *a: {"groups": []})
    monkeypatch.setattr(pm, "fx_section", lambda *a: {"pairs": []})
    monkeypatch.setattr(pm, "countries_section", lambda *a: {"countries": []})
    box = {"news": 0, "fail": 0}

    def news(since):
        box["news"] += 1
        if box["news"] <= box["fail"]:
            raise RuntimeError("down")
        return {"stories": [box["news"]]}
    monkeypatch.setattr(pm, "news_section", news)
    return str(tmp_path), box


def _saved(d):
    with open(os.path.join(d, "morning.json")) as f:
        return json.load(f)


def test_only_the_failed_section_is_retried(stubbed):
    d, box = stubbed
    box["fail"] = 1
    slept = []
    out = pm.run_until_ok(d, Adapter(), clock=lambda: NOW + dt.timedelta(seconds=sum(slept)), sleep=slept.append)
    assert slept == [300] and out["failed"] == [] and _saved(d)["news"]["stories"] == [2]
    assert _saved(d)["movers"]["generated_at"].endswith("08:45-05:00") and _saved(d)["news"]["generated_at"].endswith("08:50-05:00")


def test_a_failed_refresh_keeps_this_mornings_news_but_not_yesterdays(stubbed):
    d, box = stubbed
    pm.run(d, Adapter(), NOW)
    box["fail"] = 99
    assert pm.run(d, Adapter(), NOW + dt.timedelta(minutes=30))["news"]["stories"] == [1]
    assert _saved(d)["news"]["failed_at"].endswith("09:15-05:00")
    assert pm.run(d, Adapter(), NOW + dt.timedelta(days=1))["news"] is None


def test_retries_stop_at_the_open(stubbed):
    d, box = stubbed
    box["fail"] = 99
    slept = []
    pm.run_until_ok(d, Adapter(), clock=lambda: NOW + dt.timedelta(seconds=sum(slept)), sleep=slept.append)
    assert len(slept) == 8                                     # 8:45 to 9:25


def test_the_evening_run_refreshes_the_macro_view_only(stubbed):
    d, box = stubbed
    pm.run(d, Adapter(), NOW)
    out = pm.run(d, Adapter(), NOW + dt.timedelta(hours=9), only=("macro",))
    assert box["news"] == 1 and out["news"]["stories"] == [1] and out["macro"]["generated_at"].startswith("2026-12-28T17:45")


def test_too_few_feeds_is_a_failure():
    with pytest.raises(RuntimeError):
        pm.news_section(SINCE, fetch=lambda: ([], pm.MIN_FEEDS - 1))


def test_the_brief_read_before_the_open_is_kept(stubbed):
    d, _ = stubbed
    kept = os.path.join(d, "macro", "mornings")
    pm.run(d, Adapter(), NOW)
    pm.run(d, Adapter(), NOW + dt.timedelta(hours=9), only=pm.EVENING)
    assert os.listdir(kept) == ["2026-12-28.json"]
    with open(os.path.join(kept, "2026-12-28.json")) as f:
        assert json.load(f)["macro"]["generated_at"].endswith("08:45-05:00")


def test_trending_stocks_see_the_industries_built_in_the_same_run(stubbed):
    d, _ = stubbed
    out = pm.run(d, Adapter(), NOW, only=pm.AFTER_INDICATORS)
    assert out["trending"]["industries"]["generated_at"].endswith("08:45-05:00") and out["news"] is None


def test_a_trending_row_carries_its_move_its_news_and_its_backdrop(tmp_path):
    days = ["2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24"]
    pd.DataFrame({"date": days}).to_parquet(tmp_path / "benchmark.parquet")
    names = ["GOOD", "BAD", "FLAT"]
    pd.DataFrame([{"ticker": t, "as_of": days[-1], "ret_1d": r, "ret_5d": r, "mom_21": r, "mom_126": r, "ma200": 90.0} for t, r in zip(names, (0.12, -0.12, 0.0))]).to_parquet(tmp_path / "metrics.parquet")
    pd.DataFrame([{"ticker": t, "date": x, "volume": 300.0 if x == days[-1] else 100.0} for t in names for x in days]).to_parquet(tmp_path / "bars.parquet")
    pd.DataFrame({"ticker": ["X"], "report_date": [days[-1]], "timing": ["Before"], "actual": [1.0], "estimate": [1.0]}).to_parquet(tmp_path / "earnings.parquet")
    u = _uni([["GOOD", 100.0, "Good Corp", "Tech", 1e9], ["BAD", 80.0, "Bad", "Tech", 1e9], ["FLAT", 80.0, "Flat", "Tech", 1e9]]).assign(industry="Chips")
    ind, cds = {"industries": [{"name": "Chips", "rank": 0.4}]}, {"rows": [{"ticker": "GOOD", "spread": 90.0, "month": 5.0, "worse": False}]}
    out = pm.trending_section(str(tmp_path), Adapter(), days[-1], u, pd.Series({"GOOD": 104.0}), ind, cds)
    json.dumps(out, allow_nan=False)
    good, bad = (next(r for r in out["rows"] if r["ticker"] == t) for t in ("GOOD", "BAD"))
    assert len(out["rows"]) == 2 and good["grade"] == "solid" and good["over"] == ["now", "1D", "5D"] and good["trend"] == "up"
    assert good["volume_x"] == 3 and good["industry_rank"] == 0.4 and good["cds"]["spread"] == 90 and round(good["price"]) == 104
    assert bad["label"] == "News feed unavailable" and not bad["tested_short"]
    with pytest.raises(RuntimeError):
        pm.trending_section(str(tmp_path), Adapter(), "2026-12-28", u, pd.Series(dtype=float), ind, cds)


def test_news_trades_are_written_down_once_an_open(tmp_path, monkeypatch):
    class Store:
        def __init__(self, d): pass
        def benchmark(self, *a, **k): return pd.DataFrame({"close": [100.0]})
        def history(self, *a, **k): return pd.DataFrame({"date": [f"2026-11-{d:02d}" for d in range(1, 21)], "high": 10.5, "low": 9.5, "close": 10.0})

    class News:
        def fetch_news(self, t, start, limit): return [{"date": "2026-12-24T22:00:00+00:00", "title": f"{t} wins FDA approval", "link": "https://x"}]
    monkeypatch.setattr(pm, "BarStore", Store)
    uni = pd.DataFrame({"close": [10.0, 10.0], "name": ["Abc", "Def"], "industry": ["X", "Y"]}, index=["ABC", "DEF"])
    q = pd.DataFrame({"eth_volume": [1e6, 1e6]}, index=["ABC", "DEF"])
    since, now = dt.datetime(2026, 12, 24, 13, tzinfo=pm.ET), dt.datetime(2026, 12, 28, 9, 15, tzinfo=pm.ET)

    def go(price, at=now):
        return pm.news_trades_section(str(tmp_path), News(), uni, q, pd.Series({"SPY": 100.0, "ABC": price, "DEF": 10.0}), since, at)
    out = go(11.0)
    s = out["buys"][0]["stocks"][0]
    assert s["ticker"] == "ABC" and s["gap"] == pytest.approx(0.1) and s["stop_pct"] == pytest.approx(-0.1) and out["shorts"] == []
    go(11.5)
    log = pd.read_parquet(tmp_path / "news_trades_log.parquet")
    assert len(log) == 1 and log.iloc[0][["as_of", "side", "ticker"]].tolist() == ["2026-12-24", "buy", "ABC"]
    go(10.0, now.replace(hour=10))                    # after the open nothing is rewritten
    assert len(pd.read_parquet(tmp_path / "news_trades_log.parquet")) == 1
    go(10.0)                                          # the last list before the open counts, even an empty one
    assert pd.read_parquet(tmp_path / "news_trades_log.parquet").empty

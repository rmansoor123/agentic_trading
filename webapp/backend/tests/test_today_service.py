import datetime as dt
import json
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from barstore.market_calendar import ET                    # noqa: E402
from live_quotes import LiveQuotes                         # noqa: E402
from service import BadRequest                             # noqa: E402
from today_service import DOLLAR, WORLD_KEEP, Today        # noqa: E402

LAST, DAY = "2026-12-29", "2026-12-30"
NOW = dt.datetime(2026, 12, 30, 12, 0, tzinfo=ET)
PRICES = {"SPY": (100, 101), "XLK": (50, 49), "AA": (10, 11), "BB": (20, 21), "CC": (40, 42), "$VIX": (15, 17), "$TNX": (50.0, 50.6), "$FVX": (48.0, 48.2), "$TYX": (54.0, 54.8),
          "/CLG27": (80, 76), **{f"{p[:3]}/{p[3:]}": (1.0, 1.01 if w > 0 else 1 / 1.01) for p, w in DOLLAR.items()}}


class Schwab:
    def __init__(self, at=NOW, error=None):
        self.at, self.error = at, error

    def get(self, path, params):
        if self.error:
            raise self.error
        asked = set(params["symbols"].split(","))
        return {s: {"quote": {"lastPrice": now, "closePrice": prev, "tradeTime": self.at.timestamp() * 1000}, "regular": {"regularMarketLastPrice": prev * 1.5}}
                for s, (prev, now) in PRICES.items() if s in asked or (s.startswith("/CL") and "/CL" in asked)}


class Answer:
    def __init__(self, rows):
        self.rows = rows

    def raise_for_status(self):
        pass

    def json(self):
        return self.rows


def row(a, date, move, unit="pct", level=100.0):
    return {"id": a, "date": date, "moves": {"1D": move}, "unit": unit, "level": level}


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setenv("EODHD_API_TOKEN", "x")
    days = [d.strftime("%Y-%m-%d") for d in pd.bdate_range(end=LAST, periods=25)]
    pd.DataFrame([{"ticker": t, "date": d, "close": float(p[0]), "volume": 1e7} for t, p in PRICES.items() if t.isalpha() for d in days]).to_parquet(tmp_path / "bars.parquet")
    pd.DataFrame([{"ticker": t, "name": t, "type": "common", "sector": "Technology", "industry": "Chips", "market_cap": 1e9} for t in ("AA", "BB", "CC")]).to_parquet(tmp_path / "securities.parquet")
    at = {"last_session": LAST, "generated_at": f"{DAY}T09:15-05:00"}
    json.dump({"board": {**at, "groups": [{"rows": [row("SPY", LAST, -0.5), row("UK10Y.GBOND", DAY, 1.7, "bp", 5.0), row("US10Y.GBOND", DAY, 2.0, "bp", 5.10), row("CDX_IG", LAST, 0.4)]}]}, "industries": {**at, "industries": []},
               "trending": {**at, "rows": [{"ticker": "AA"}]}}, open(tmp_path / "morning.json", "w"))
    asked = []

    def get(url, **k):
        asked.append(url)
        ts = dt.datetime(2026, 12, 30, 6, 0, tzinfo=dt.timezone.utc).timestamp()
        return Answer([{"code": "N225.INDX", "close": 102, "previousClose": 100, "timestamp": ts}, {"code": "GDAXI.INDX", "close": 90, "previousClose": 100, "timestamp": ts - 86400},
                       {"code": "SSEC.INDX", "close": "NA", "previousClose": 100, "timestamp": "NA"}, {"code": "USDINR.FOREX", "close": 99, "previousClose": 100, "timestamp": ts}])

    def build(**k):
        clock = [1000.0]
        t = Today(str(tmp_path), quotes=LiveQuotes(Schwab(**k)), get=get, clock=lambda: clock[0])
        t.asked, t.now = asked, clock
        return t
    return build


def test_macro_rows_in_their_own_units(make):
    v = make().page("macro", NOW)["values"]
    got = {k: v[k]["move"] for k in v}
    assert got["SPY"] == pytest.approx(0.01) and got["VIX.INDX"] == pytest.approx(2) and got["US10Y.GBOND"] == pytest.approx(6)       # percent, points, basis points
    assert got["US30Y.GBOND-US5Y.GBOND"] == pytest.approx(6) and "US10Y.GBOND-DE10Y.GBOND" not in got and got["WTI"] == pytest.approx(-0.05) and v["WTI"]["price"] == 76
    assert got["DXY.INDX"] == pytest.approx(1.01 ** sum(abs(w) for w in DOLLAR.values()) - 1)
    assert got["N225.INDX"] == pytest.approx(0.02) and got["USDINR"] == pytest.approx(-0.01) and got["UK10Y.GBOND"] == 1.7
    assert not {"GDAXI.INDX", "SSEC.INDX", "CDX_IG"} & set(got)      # yesterday's price, no price, published once a day


def test_world_markets_are_asked_once_in_ten_minutes(make):
    t = make()
    t.page("macro", NOW); t.page("macro", NOW)
    assert len(t.asked) == 1
    t.now[0] += WORLD_KEEP
    t.page("macro", NOW)
    assert len(t.asked) == 2


def test_an_industry_is_the_average_of_its_stocks(make):
    d = make().page("industries", NOW)
    assert d["date"] == DAY and d["is_today"]
    assert d["values"]["industry:Chips"]["move"] == pytest.approx((0.1 + 0.05 + 0.05) / 3) and d["values"]["Technology"]["move"] == pytest.approx(-0.02)


def test_after_the_close_the_day_ends_at_the_regular_price(make):
    late = dt.datetime(2026, 12, 30, 18, 0, tzinfo=ET)
    assert make(at=late).page("trending", late)["values"]["AA"]["move"] == pytest.approx(0.5)


def test_says_why_there_is_nothing(make):
    assert "Schwab" in make(error=ValueError("x")).page("trending", NOW)["why"]
    old = make(at=dt.datetime(2026, 12, 29, 15, 0, tzinfo=ET)).page("trending", NOW)
    assert not old["on"] and LAST in old["why"]
    assert not make().page("running", NOW)["on"]                     # not built yet
    with pytest.raises(BadRequest):
        make().page("nope", NOW)


def test_the_address_answers(tmp_path):
    from fastapi.testclient import TestClient

    from app import create_app
    r = TestClient(create_app(str(tmp_path))).get("/api/today-moves?page=trending")
    assert r.status_code == 200 and r.json() == {"on": False, "why": "This page has not been built yet", "values": {}}


def test_news_movers_takes_the_reason_trending_found(tmp_path):
    from app import with_trending_reasons
    t = {"over": ["1D"], "headline": {"title": "Court"}, "side": 1, "label": "L"}
    json.dump({"trending": {"last_session": LAST, "rows": [{"ticker": "A", "grade": "explained", **t}, {"ticker": "B", "grade": "other", **t}, {"ticker": "C", "grade": "solid", **t}]}}, open(tmp_path / "morning.json", "w"))
    moves = [{"ticker": x, "reason": r, "ret": 0.1} for x, r in (("A", "other"), ("B", "none"), ("C", "deal"))]
    assert ["found" in m for m in with_trending_reasons({"as_of": LAST, "moves": moves}, str(tmp_path))["moves"]] == [True, False, False]
    assert "found" not in with_trending_reasons({"as_of": DAY, "moves": [dict(moves[1], ticker="A")]}, str(tmp_path))["moves"][0]


def test_the_price_now_is_the_last_close_plus_todays_move(make):
    v = make().page("macro", NOW)["values"]
    assert v["SPY"]["price"] == 101 and v["VIX.INDX"]["price"] == 17 and v["N225.INDX"]["price"] == 102
    assert v["US10Y.GBOND"]["price"] == pytest.approx(5.10 - 0.02 + 0.06)      # this morning's 5.10 was 2 points up from the close
    assert v["UK10Y.GBOND"]["price"] == pytest.approx(5.0)                       # no live source: still this morning's

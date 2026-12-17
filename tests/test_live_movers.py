import datetime as dt
import math
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from barstore.intraday.budget import BudgetGuard, Pace
from barstore.intraday.movers import batches, compute_movers, parse_quotes, vendor_symbol
from barstore.intraday.rvol import cumulative_curve, expected_fraction

ET = ZoneInfo("America/New_York")
TODAY = "2026-12-17"


def _ts(hh, mm, day=17):
    return dt.datetime(2026, 12, day, hh, mm, tzinfo=ET).timestamp()


# ---- budget -------------------------------------------------------------------
def test_budget_guard_thresholds():
    g = BudgetGuard(slow_at=80_000, stop_at=90_000)
    assert g.pace(79_999) is Pace.NORMAL
    assert g.pace(80_000) is Pace.SLOW
    assert g.pace(90_000) is Pace.STOP
    assert g.can_spend(89_000, 999) and not g.can_spend(89_000, 1_000)
    assert BudgetGuard.from_config({"budget_slow_at": 5, "budget_stop_at": 7}) == BudgetGuard(5, 7)


# ---- polling helpers ------------------------------------------------------------
def test_batches_and_vendor_symbols():
    assert batches(list("ABCDE"), 2) == [["A", "B"], ["C", "D"], ["E"]]
    assert vendor_symbol("BRK.B") == "BRK-B.US" and vendor_symbol("BRK-B") == "BRK-B.US"


def test_parse_quotes_drops_unusable_rows():
    rows = [{"code": "AAPL.US", "timestamp": 1, "close": 10, "previousClose": 9, "volume": 5,
             "open": 9.5, "high": 10, "low": 9},
            {"code": "ZZZZ.US", "timestamp": "NA", "close": "NA"}]
    q = parse_quotes(rows, polled_at=2)
    assert list(q["ticker"]) == ["AAPL"] and q.iloc[0]["prev_close"] == 9


# ---- contribution math ------------------------------------------------------------
def _holdings():
    return pd.DataFrame({"ticker": ["AAA", "BBB", "CCC"], "name": ["A", "B", "C"],
                         "sector": ["Tech", "Tech", "Energy"], "weight": [0.5, 0.3, 0.2]})


def _quotes():
    return pd.DataFrame([
        # an older poll of AAA that must be superseded by the later one
        {"ticker": "AAA", "ts": _ts(10, 0), "open": 0, "high": 0, "low": 0, "close": 101.0,
         "prev_close": 100.0, "volume": 1, "polled_at": 1},
        {"ticker": "AAA", "ts": _ts(12, 45), "open": 0, "high": 0, "low": 0, "close": 102.0,
         "prev_close": 100.0, "volume": 5_000, "polled_at": 2},
        {"ticker": "BBB", "ts": _ts(12, 45), "open": 0, "high": 0, "low": 0, "close": 45.0,
         "prev_close": 50.0, "volume": 100, "polled_at": 2},
        # yesterday's quote: stale, must not count as today's move
        {"ticker": "CCC", "ts": _ts(15, 59, day=16), "open": 0, "high": 0, "low": 0,
         "close": 30.0, "prev_close": 20.0, "volume": 1, "polled_at": 2},
    ])


def test_contribution_is_weight_times_return_from_previous_close():
    m = compute_movers(_holdings(), _quotes(), TODAY)
    assert m["n_fresh"] == 2 and m["n_stale"] == 1
    up, down = m["top_up"], m["top_down"]
    assert up[0]["ticker"] == "AAA" and up[0]["ret"] == pytest.approx(0.02)
    assert up[0]["contrib"] == pytest.approx(0.5 * 0.02)
    assert down[0]["ticker"] == "BBB" and down[0]["contrib"] == pytest.approx(0.3 * -0.10)
    assert m["index_move"] == pytest.approx(0.01 - 0.03)
    tech = next(s for s in m["sectors"] if s["sector"] == "Tech")
    assert tech["contrib"] == pytest.approx(-0.02) and tech["ret"] == pytest.approx(-0.02 / 0.8)
    assert m["advancers"] == 1 and m["decliners"] == 1


def test_fresher_stream_price_overrides_the_delayed_quote():
    stream = {"AAA": {"price": 104.0, "ts": _ts(13, 0)},          # newer than the 12:45 quote
              "BBB": {"price": 60.0, "ts": _ts(12, 0)}}           # older: ignored
    m = compute_movers(_holdings(), _quotes(), TODAY, stream=stream)
    aaa = next(r for r in m["top_up"] if r["ticker"] == "AAA")
    assert aaa["price"] == 104.0 and aaa["ret"] == pytest.approx(0.04)
    assert m["top_down"][0]["price"] == 45.0


def test_relative_volume_uses_time_of_day():
    adv = {"AAA": 39_000.0}
    lin = compute_movers(_holdings(), _quotes(), TODAY, adv=adv)
    # 12:45 ET = 195 minutes in = half the session on a straight line
    assert lin["top_up"][0]["rvol"] == pytest.approx(5_000 / (39_000 * 0.5))
    assert lin["curve_source"] == "linear"
    curve = [min(1.0, 0.3 + 0.7 * (i + 1) / 78) for i in range(78)]
    shaped = compute_movers(_holdings(), _quotes(), TODAY, adv=adv, curve=curve)
    assert shaped["top_up"][0]["rvol"] < lin["top_up"][0]["rvol"]   # front-loaded curve expects more


def test_expected_fraction_bounds_and_interpolation():
    curve = [(i + 1) / 78 for i in range(78)]
    assert expected_fraction(-5, curve) == 0.0 and expected_fraction(400, curve) == 1.0
    assert expected_fraction(195, curve) == pytest.approx(0.5)
    assert expected_fraction(195, None) == pytest.approx(0.5)


def test_cumulative_curve_from_minute_bars_in_et():
    rows = []
    for d in pd.bdate_range("2026-01-05", periods=25):       # winter: 09:30 ET = 14:30 UTC
        open_utc = pd.Timestamp(d.date()).tz_localize(ET) + pd.Timedelta(hours=9, minutes=30)
        for m in range(390):
            vol = 3.0 if m < 30 else 1.0                       # heavy open
            rows.append({"timestamp": int(open_utc.timestamp()) + 60 * m, "volume": vol})
        rows.append({"timestamp": int(open_utc.timestamp()) - 3600, "volume": 999})   # pre-market
    c = cumulative_curve(pd.DataFrame(rows), min_days=20)
    assert len(c) == 78 and c[-1] == pytest.approx(1.0)
    assert c[5] == pytest.approx(90 / 450)                      # first 30 min of 450 units
    assert cumulative_curve(pd.DataFrame(rows[:390]), min_days=20) is None


def test_quote_view_for_watchlist_names():
    from barstore.intraday.movers import quote_view
    v = quote_view(_quotes(), TODAY, adv={"AAA": 39_000.0},
                   stream={"BBB": {"price": 55.0, "ts": _ts(13, 0)}})
    assert set(v) == {"AAA", "BBB"}                       # CCC is stale
    assert v["AAA"]["ret"] == pytest.approx(0.02) and v["AAA"]["rvol"] == pytest.approx(5000 / 19500)
    assert v["BBB"]["price_source"] == "stream" and v["BBB"]["ret"] == pytest.approx(0.10)
    assert v["BBB"]["rvol"] is None                        # no average volume known

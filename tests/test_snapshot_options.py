import datetime as dt
import json
import math

import numpy as np
import pandas as pd
import pytest
import requests

import snapshot_options as so
from barstore.market_calendar import ET
from barstore.schwab import client as S
from barstore.schwab import snapshots as SN
from barstore.schwab.chains import dividend_expected, iv_spread

NAMES = ["AAA", "BBB", "CCC", "DDD", "EEE"]


def _at(day, h, m=0):
    return dt.datetime(2026, 12, day, h, m, tzinfo=ET)


def _bs(s, k, t, r, vol, call):
    d1 = (math.log(s / k) + (r + vol ** 2 / 2) * t) / (vol * math.sqrt(t))
    d2 = d1 - vol * math.sqrt(t)
    n = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))      # noqa: E731
    c = s * n(d1) - k * math.exp(-r * t) * n(d2)
    vega = s * math.sqrt(t) * math.exp(-d1 ** 2 / 2) / math.sqrt(2 * math.pi) / 100
    return (c if call else c - s + k * math.exp(-r * t)), vega


def _expiry(call_vol, put_vol, s=100.0, r=0.04, dte=10):
    rows = []
    for k in (95.0, 97.5, 100.0, 102.5, 105.0):
        for pc, v in (("C", call_vol), ("P", put_vol)):
            mid, vega = _bs(s, k, dte / 365, r, v, pc == "C")
            rows.append({"underlying_price": s, "dte": dte, "strike": k, "put_call": pc,
                         "bid": mid - 0.01, "ask": mid + 0.01, "vega": vega})
    return pd.DataFrame(rows)


@pytest.mark.parametrize("call,put", [(0.30, 0.30), (0.32, 0.30), (0.28, 0.31)])
def test_iv_spread_recovers_the_volatility_gap_from_prices(call, put):
    assert iv_spread(_expiry(call, put), 0.04) == pytest.approx((call - put) * 100, abs=0.1)


def test_iv_spread_needs_two_sided_quotes():
    e = _expiry(0.3, 0.3)
    e.loc[e.put_call == "P", "bid"] = 0.0
    assert np.isnan(iv_spread(e, 0.04))


def test_dividend_expected_follows_each_payers_rhythm():
    a = pd.DataFrame([("Q", d) for d in ("2026-03-30", "2026-06-29", "2026-09-28")]
                     + [("LATER", d) for d in ("2026-05-15", "2026-08-14", "2026-11-13")]
                     + [("LATE_THIS_TIME", d) for d in ("2026-03-25", "2026-06-15", "2026-09-15")]
                     + [("FAR_EXPIRY", d) for d in ("2026-04-15", "2026-07-15", "2026-10-15")]
                     + [("NEAR_EXPIRY", d) for d in ("2026-04-15", "2026-07-15", "2026-10-15")]
                     + [("STOPPED", d) for d in ("2025-03-28", "2025-06-27")],
                     columns=["ticker", "ex_date"]).assign(type="dividend")
    days = pd.Series(9.0, index=sorted(set(a["ticker"])))
    days["FAR_EXPIRY"] = 24.0
    assert dividend_expected(a, "2026-12-22", days) == {"Q", "LATE_THIS_TIME", "FAR_EXPIRY"}


def test_iv_spread_is_missing_when_quotes_are_too_wide_to_tell():
    e = _expiry(0.3, 0.3)
    e["ask"] += 1.5
    assert np.isnan(iv_spread(e, 0.04))


class FakeMD:
    """`down(call number)` -> the network fails; `bad` symbols get HTTP 400."""

    def __init__(self, down=lambda n: False, bad=(), auth=False):
        self.down, self.bad, self.auth, self.n = down, bad, auth, 0

    def chain(self, symbol, frm, to):
        self.n += 1
        if self.auth:
            raise S.SchwabAuthError("Schwab login expired")
        if self.down(self.n):
            raise requests.ConnectionError("down")
        if symbol in self.bad:
            raise RuntimeError("Schwab GET chains failed: HTTP 400 x")
        q = {"strikePrice": 100, "daysToExpiration": 10, "bid": 2, "ask": 2.2, "totalVolume": 5,
             "volatility": 30.0, "delta": 0.5, "vega": 0.1}
        return {"status": "SUCCESS", "symbol": symbol, "underlying": {"last": 100.0},
                "callExpDateMap": {"x:10": {"100": [q]}}, "putExpDateMap": {"x:10": {"100": [q]}}}


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += dt.timedelta(seconds=s)


@pytest.fixture
def data(tmp_path):
    (tmp_path / "macro").mkdir()
    pd.DataFrame({"series": ["UST3M"], "date": ["2026-12-21"], "available": ["2026-12-22"],
                  "value": [4.0]}).to_parquet(tmp_path / "macro" / "series.parquet")
    return str(tmp_path)


def _run(data, md, start, names=NAMES):
    c = Clock(start)
    return so.run(data, md, names, clock=c.now, sleep=c.sleep, progress=lambda m: None), c


def _summary(data):
    return pd.read_parquet(f"{data}/options/summary.parquet").set_index("underlying")


def test_normal_day(data):
    st, _ = _run(data, FakeMD(bad=("EEE",)), _at(23, 15, 30))
    assert (st["status"], st["underlyings"], st["rejected"], st["retrying"]) == ("ok", 4, 1, False)
    s = _summary(data)
    assert s["iv_spread"].notna().all() and not s["late"].any()


@pytest.mark.parametrize("now", [_at(25, 15, 30), _at(26, 15, 30), _at(23, 12, 30), _at(23, 20, 30)])
def test_nothing_is_fetched_outside_the_window(data, now):
    md = FakeMD()
    _run(data, md, now)
    assert md.n == 0


def test_early_close_runs_at_1230_eastern(data):
    st, _ = _run(data, FakeMD(), _at(24, 12, 30))
    assert st["status"] == "ok"


def test_a_taken_day_is_not_fetched_again(data):
    _run(data, FakeMD(), _at(23, 15, 30))
    md = FakeMD()
    _run(data, md, _at(23, 17, 30))
    assert md.n == 0


def test_only_the_dropped_names_are_retried_and_late_ones_lose_only_their_own_prices(data):
    md = FakeMD(down=lambda n: 4 <= n <= 15)
    st, c = _run(data, md, _at(23, 15, 50))
    assert st["status"] == "ok" and st["underlyings"] == 5 and c.t > _at(23, 16)
    s = _summary(data)
    assert list(s.index[s["late"]]) == ["DDD", "EEE"]
    assert s.loc["AAA", "iv_spread"] == s.loc["AAA", "iv_spread"] and s.loc["DDD", ["iv_spread", "skew"]].isna().all()
    assert (s["call_volume"] == 5).all()


def test_a_pass_that_runs_past_the_close_keeps_the_names_fetched_in_time(data):
    c = Clock(_at(23, 15, 57))

    class Slow(FakeMD):
        def chain(self, *a):
            c.t += dt.timedelta(minutes=1)
            return super().chain(*a)

    so.run(data, Slow(), NAMES, clock=c.now, sleep=c.sleep, progress=lambda m: None)
    s = _summary(data)
    assert list(s.index[s["late"]]) == ["DDD", "EEE"]
    assert s.loc[["AAA", "BBB", "CCC"], "iv_spread"].notna().all()


def test_a_dead_network_is_abandoned_quickly_and_retried_until_evening(data):
    names = [f"T{i}" for i in range(100)]
    md = FakeMD(down=lambda n: True)
    st, c = _run(data, md, _at(23, 19, 45), names)
    assert st["status"] == "failed" and st["reason"] == "network" and st["retrying"] is False
    assert md.n == 3 * so.MAX_STREAK and c.t < _at(23, 20)
    assert SN.read_status(data)["missing"] == 100


def test_an_expired_login_is_not_retried(data):
    st, c = _run(data, FakeMD(auth=True), _at(23, 15, 30))
    assert st["reason"] == "login" and st["status"] == "failed" and c.t == _at(23, 15, 30)


def test_resummarize_keeps_late_names_late(data):
    _run(data, FakeMD(down=lambda n: 4 <= n <= 15), _at(23, 15, 50))
    before = _summary(data)
    so.resummarize(data, progress=lambda m: None)
    pd.testing.assert_frame_equal(before, _summary(data))


def test_report_lists_missed_sessions_but_not_holidays(tmp_path):
    assert SN.report(str(tmp_path), _at(23, 21))["missed"] == []        # never started
    folder = tmp_path / "options" / "chains"
    folder.mkdir(parents=True)
    for d in ("2026-12-21", "2026-12-24"):
        (folder / f"{d}.parquet").write_bytes(b"")
    (tmp_path / "options" / "status.json").write_text(json.dumps({"date": "2026-12-24", "status": "ok"}))
    r = SN.report(str(tmp_path), _at(28, 10))
    assert r["missed"] == ["2026-12-22", "2026-12-23"] and r["last"] == "2026-12-24" and r["status"] == "ok"
    assert "2026-12-28" in SN.report(str(tmp_path), _at(28, 20, 30))["missed"]

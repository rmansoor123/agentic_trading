import json

import pandas as pd
import pytest

from barstore import focus


def _leads(day, n=12, **over):
    base = {"as_of": day, "source": "lab", "bucket": 3, "side": "short", "sector": "Tech", "market_cap": 1e9,
            "entry": 10.0, "stop": 11.0, "target": 7.0, "dollar_volume": 5e6, "signals": "[]"}
    return [{**base, "ticker": f"T{i:02d}", "strength": 1 - i / 100, **over} for i in range(n)]


def _prices(tickers, days, step):
    c = pd.DataFrame({t: [100 * (1 + step * i) for i in range(len(days))] for t in tickers}, index=days)
    c["SPY"] = 100.0
    return c.copy(), c


def test_the_rule_takes_only_the_strongest_tested_five_day_shorts():
    rows = _leads("2026-12-28") + _leads("2026-12-28", 3, source="lab_large", strength=2.0) \
        + _leads("2026-12-28", 3, bucket=2, strength=2.0) + _leads("2026-12-28", 3, side="long", strength=2.0)
    got = focus.pick(pd.DataFrame(rows))
    assert got["ticker"].tolist() == [f"T{i:02d}" for i in range(10)]


def test_a_falling_stock_is_a_gain_from_the_next_open():
    days = [f"2026-12-{d:02d}" for d in range(1, 9)]
    o, c = _prices(["A"], days, -0.01)
    r = focus.results(pd.DataFrame({"as_of": [days[0], days[5]], "ticker": ["A", "A"]}), o, c)
    assert r["ret"].iloc[0] == pytest.approx(1 - 95 / 99)       # open of day 2 to close of day 6
    assert r["done"].tolist() == [True, False] and r["days"].tolist() == [5, 2]
    assert focus.summary(r)["n"] == 1 and focus.summary(r)["win"] == 1.0


def test_record_keeps_live_days_apart_from_days_seen_before_the_rule():
    days = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2026-12-14", "2027-01-08")]
    names = [f"T{i:02d}" for i in range(12)]
    o, c = _prices(names, days, -0.01)
    journal = pd.DataFrame(_leads("2026-12-14") + _leads("2026-12-29")).rename(columns={"side": "direction"})
    out = focus.build(pd.DataFrame(_leads("2027-01-08") + _leads("2027-01-08", 1, bucket=4)), journal, o, c,
                      {"T00": "Tee"}, {"T01": "2027-01-12", "T02": "2027-02-10"})
    assert out["record"]["replayed"]["lists"] == 1 and out["record"]["live"]["lists"] == 1
    assert out["record"]["sessions_used"] == sum(d >= focus.FROZEN_FROM for d in days)
    assert out["leads"][0]["name"] == "Tee" and out["leads"][0]["also"] == [4]
    assert out["leads"][1]["report_date"] == "2027-01-12"
    assert out["leads"][2]["report_date"] is None               # after the hold: not worth a flag
    json.dumps(out, allow_nan=False)


def test_reasons_are_in_plain_words():
    c = pd.DataFrame({"A": [10.0] * 11 + [13.0]})
    s = json.dumps([{"signal": "earnings_surprise", "percentile": 0.03}, {"signal": "mfi_reversal", "percentile": 0.6}])
    assert focus.reasons("A", c, s) == ["up 30% in 1 session", "up 30% in 5 sessions", "weak earnings against estimates"]


def test_company_names_lose_the_share_class_and_nothing_else():
    from precompute_focus import _TAIL
    names = {"Cloudflare Inc": "Cloudflare Inc", "Widepoint C": "Widepoint", "Fold Holdings, Inc. - Class A Common Stock": "Fold Holdings, Inc.",
             "Radware Ltd. - Ordinary Shares": "Radware Ltd."}
    assert {k: _TAIL.sub("", k).strip(" ,-") for k in names} == names


def test_buy_reasons_name_the_fall_and_the_strengths():
    c = pd.Series([10.0] * 11 + [8.0])
    assert focus.buy_reasons(c, {"earnings_surprise": 0.95, "mfi_reversal": 0.5}) == ["down 20% in 1 session", "down 20% in 5 sessions", "strong earnings against estimates"]
    assert focus.buy_reasons(pd.Series([10.0] * 12), {}) == ["ranks high on the mix of signals"]

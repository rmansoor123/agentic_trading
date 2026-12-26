import datetime as dt
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from barstore import practice_plans as Q

DAYS = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2026-12-28", periods=30)]
EARLY = dt.datetime(2026, 12, 29, 1, tzinfo=dt.timezone.utc)
DIP, PAIR = {"buy": "A", "buy_name": "Aa"}, {"buy": "SMH", "short": "XLK", "buy_name": "s", "short_name": "t", "z": 3}
EMPTY = pd.DataFrame(columns=Q.COLUMNS)


def bars(first, last, n=10, days=DAYS):
    x = pd.DataFrame({"open": [first] * n, "close": [last] * n}, index=days[1:n + 1])
    return x


def test_a_trade_is_logged_once_before_the_open_or_never():
    log = Q.record(EMPTY, "dips", DAYS[0], [DIP], DAYS[:1], EARLY, DAYS[1])
    assert len(log) == 1 and len(Q.record(log, "dips", DAYS[0], [{**DIP, "buy": "B"}], DAYS[:1], EARLY, DAYS[1])) == 1
    late = dt.datetime(2026, 12, 29, 14, 30, tzinfo=dt.timezone.utc)
    assert Q.record(EMPTY, "dips", DAYS[0], [DIP], DAYS[:1], late, DAYS[1]).empty


def test_a_name_or_pair_is_not_entered_again_until_its_trade_is_over():
    log = Q.record(EMPTY, "pairs", DAYS[0], [PAIR], DAYS[:1], EARLY, DAYS[1])
    turned = {**PAIR, "buy": "XLK", "short": "SMH"}
    assert len(Q.record(log, "pairs", DAYS[9], [turned], DAYS[:10], EARLY, DAYS[10])) == 1
    assert len(Q.record(log, "pairs", DAYS[10], [turned], DAYS[:11], EARLY, DAYS[11])) == 2


def test_gains_on_both_sides_and_a_pair_needs_both_legs():
    log = Q.record(Q.record(EMPTY, "dips", DAYS[0], [DIP], DAYS[:1], EARLY, DAYS[1]), "pairs", DAYS[0], [PAIR], DAYS[:1], EARLY, DAYS[1])
    b = {"A": bars(100, 110), "SMH": bars(100, 104), "XLK": bars(100, 103)}
    dip, pair = Q.trades(log, b, bars(100, 102))
    assert (dip["status"], dip["exit_date"]) == ("closed", DAYS[10]) and dip["ret"] == pytest.approx(0.10) and dip["vs_spy"] == pytest.approx(0.08)
    assert pair["ret"] == pytest.approx(0.01) and pair["vs_spy"] is None and pair["legs"][1]["ret"] == pytest.approx(-0.03)
    del b["XLK"]
    assert Q.trades(log, b, bars(100, 102))[1]["status"] == "no_fill"
    assert [r["status"] for r in Q.trades(log, b, bars(1, 1, 0))] == ["waiting"] * 2
    assert Q.trades(log, {"A": bars(100, 90, 3)}, bars(100, 100, 3))[0]["days"] == 3
    v = Q.view([dip, pair])
    json.dumps(v, allow_nan=False)
    assert v["tracks"][0]["totals"]["dollars"] == pytest.approx(100) and v["tracks"][1]["totals"]["vs_spy"] is None


def test_the_job_logs_scores_and_can_run_twice(tmp_path, monkeypatch):
    import precompute_practice_plans as J

    class Store:
        def __init__(self, d): pass
        def benchmark(self, *a, **k): return bars(100, 101, 4).rename_axis("date").reset_index()
        def history(self, t, *a, **k): return bars(100, 105, 4).rename_axis("date").reset_index()
    monkeypatch.setattr(J, "BarStore", Store)
    pick = lambda now: (DAYS[:1], {"dips": [DIP], "pairs": [PAIR]}, {"buys": []})
    first = J.run(str(tmp_path), EARLY, pick)
    assert J.run(str(tmp_path), EARLY, pick) == first and len(first) == 2 and first[0]["status"] == "open" and first[1]["ret"] == pytest.approx(0)


def test_the_home_page_gets_the_reasons_levels_and_only_a_near_report():
    c = pd.DataFrame({"A": [50.0] * 100 + [110.0] * 29 + [100.0], "B": [50.0] * 129 + [40.0]})
    w = {"close": c, "raw_close": c, "volume": c * 0 + 1e6}
    info = pd.DataFrame({"name": ["Aa Inc. - Common Stock"], "industry": ["Software"], "market_cap": [float("nan")]}, index=["A"])
    a, b = Q.details(["B", "A"], w, pd.Series({"A": 4.0, "B": 0.0}), info, {"A": "2027-01-08", "B": "2027-02-01"}, "2026-12-28")
    json.dumps([a, b], allow_nan=False)
    assert (a["ticker"], a["name"], a["stop"], a["target"], a["report_date"]) == ("A", "Aa Inc.", 92.0, 112.0, "2027-01-08")
    assert a["why"] == ["up 100% in 6 months", "9% below its 20-day high", "strong industry: Software"]
    assert b["stop"] is None and b["report_date"] is None and len(b["chart"]) == 30

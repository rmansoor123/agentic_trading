import pandas as pd
import pytest

from barstore import plan as P


def cand(t, ind="X", dv=50e6, rep=None):
    return {"ticker": t, "industry": ind, "dollar_volume": dv, "report_date": rep}


def test_sessions_after_skips_weekends_and_holidays():
    assert P.sessions_after("2026-12-29", 1) == "2026-12-30"
    assert P.sessions_after("2026-12-31", 1) == "2027-01-04"


def test_choose_applies_every_filter_in_order():
    rows = [cand("BOTH", "A"), cand("THIN", "B", 1e6), cand("REPORT", "C", rep="2027-01-05"), cand("ONE", "D", rep="2027-03-01"), cand("TWIN", "D"), cand("DEAL", "E"), cand("TWO", "F"),
            cand("THREE", None), cand("LATE", "G")]
    out, left = P.choose("buy", rows, {"BOTH"}, "2026-12-29", lambda c: c["ticker"] == "DEAL")
    assert [c["ticker"] for c in out] == ["ONE", "TWO", "THREE"]
    assert [x["ticker"] for x in left] == ["BOTH", "THIN", "REPORT", "TWIN", "DEAL"]


def test_no_industry_does_not_count_as_the_same_industry():
    out, _ = P.choose("short", [cand("A", None), cand("B", None)], set(), "2026-12-29")
    assert len(out) == 2


def test_levels_and_advice():
    stop, target = P.levels("buy", 100.0, 4.0)
    assert (stop, target) == pytest.approx((-0.08, 0.12))
    assert P.advice("buy", -0.09, stop, target) and P.advice("buy", 0.06, stop, target) and P.advice("buy", 0.01, stop, target) is None
    assert P.levels("short", 100.0, 4.0) == (0.20, None)
    assert P.advice("short", 0.21, 0.2, None) and P.advice("short", -0.11, 0.2, None) and P.advice("short", 0.05, 0.2, None) is None


DAYS = ["2026-12-29", "2026-12-30", "2026-12-31", "2027-01-04", "2027-01-05", "2027-01-06"]


def bars(rows):
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=DAYS[:len(rows)]).astype(float)


def log(side, stop, target):
    return pd.DataFrame([{"as_of": DAYS[0], "side": side, "ticker": "A", "name": "A", "source": "s", "stop": stop, "target": target, "recorded_at": ""}])


FLAT = bars([[10, 10, 10, 10]] * 6)


def test_a_buy_runs_to_its_target_or_stop():
    b = bars([[100, 100, 100, 100], [100, 104, 97, 101], [101, 113, 100, 110]])
    r = P.trades(log("buy", -0.08, 0.12), {"A": b}, FLAT.head(3))[0]
    assert (r["status"], r["how"], r["days"], r["ret"], r["vs_spy"]) == ("closed", "target", 2, pytest.approx(0.12), pytest.approx(0.12))
    b = bars([[100, 100, 100, 100], [100, 113, 90, 101]])                 # both on one day: the stop counts
    assert P.trades(log("buy", -0.08, 0.12), {"A": b}, FLAT.head(2))[0]["ret"] == pytest.approx(-0.08)
    b = bars([[100, 100, 100, 100], [100, 101, 99, 100], [80, 85, 79, 84]])   # a gap through the stop fills at the open
    assert P.trades(log("buy", -0.08, 0.12), {"A": b}, FLAT.head(3))[0]["ret"] == pytest.approx(-0.20)


def test_a_short_runs_five_sessions_unless_it_jumps():
    b = bars([[100, 100, 100, 100]] * 5 + [[95, 96, 89, 90]])
    r = P.trades(log("short", 0.20, float("nan")), {"A": b}, FLAT)[0]
    assert (r["status"], r["how"], r["exit_date"], r["ret"]) == ("closed", "time", DAYS[5], pytest.approx(0.10))
    b = bars([[100, 100, 100, 100], [100, 100, 99, 100], [150, 160, 140, 150]])
    r = P.trades(log("short", 0.20, float("nan")), {"A": b}, FLAT.head(3))[0]
    assert (r["how"], r["ret"]) == ("stop", pytest.approx(-0.50))


def test_waiting_and_no_fill_and_summary():
    assert P.trades(log("buy", -0.1, 0.1), {}, FLAT.head(1))[0]["status"] == "waiting"
    assert P.trades(log("buy", -0.1, 0.1), {}, FLAT.head(2))[0]["status"] == "no_fill"
    s = P.summary(P.trades(log("buy", -0.1, 0.1), {"A": FLAT.head(3)}, FLAT.head(3)))
    assert s["buy"]["open"] == 1 and s["buy"]["ret"] == 0 and "ret" not in s["short"]


def test_a_price_held_by_a_takeover_is_seen():
    held = [7.70, 7.71, 7.72, 7.74, 7.74, 7.74, 7.75, float("nan"), 7.75, 7.75, 7.74, 7.74]
    assert P.pinned(held) and not P.pinned(held[-8:]) and not P.pinned(held[:-1] + [7.80])

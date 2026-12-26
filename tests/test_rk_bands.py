import numpy as np
import pandas as pd
import pytest

from barstore.rk import bands as B

ENDS = pd.date_range("2022-03-31", periods=10, freq="QE").strftime("%Y-%m-%d")


def _q(t="A", lag=35, **over):
    q = pd.DataFrame({"ticker": t, "quarter": ENDS, "filed": (pd.to_datetime(ENDS) + pd.Timedelta(days=lag)).strftime("%Y-%m-%d"), "revenue": np.arange(10) + 100.0, "gross_profit": 50.0, "ebitda": 30.0,
                      "net_income": 10.0, "free_cash": 8.0, "assets": 400.0, "equity": 200.0, "net_debt": 50.0, "shares": 10.0})
    return q.assign(**over)


def test_twelve_month_sums_and_the_year_before():
    s = B.statements(_q())
    assert len(s) == 7 and s["revenue"].iloc[-1] == 106 + 107 + 108 + 109 and s["revenue_before"].iloc[-1] == 102 + 103 + 104 + 105 and np.isnan(s["revenue_before"].iloc[0])


def test_nothing_is_used_before_it_was_public():
    s = B.statements(_q())
    last = pd.Timestamp(ENDS[-1])
    day = lambda n: (last + pd.Timedelta(days=n)).strftime("%Y-%m-%d")
    assert B.public_at(s, day(34)).loc["A", "quarter"] == ENDS[-2] and B.public_at(s, day(35)).loc["A", "quarter"] == ENDS[-1]
    assert B.public_at(s, day(300)).empty                         # too old to use
    same_day = B.statements(_q(lag=0))                            # a filing date nobody could have met
    assert B.public_at(same_day, day(59)).loc["A", "quarter"] == ENDS[-2] and B.public_at(same_day, day(60)).loc["A", "quarter"] == ENDS[-1]
    assert B.public_at(B.statements(_q().assign(filed=None)), day(59)).loc["A", "quarter"] == ENDS[-2]


def test_a_missing_quarter_breaks_the_sum():
    s = B.statements(_q().drop(index=6))
    assert ENDS[7] not in set(s["quarter"]) and ENDS[5] in set(s["quarter"])


def test_bands_do_not_overlap_and_move_with_the_market():
    cap = pd.Series({"L": 30e9, "M": 9e9, "S": 2e9, "T": 0.2e9})
    big = pd.Series(1e9, index=cap.index)
    pick = lambda b, scale=1.0: list(B.in_band(b, cap, big * 0 + 50, big, scale))
    assert [pick(b) for b in B.BANDS] == [["L"], ["M"], ["S"]]
    assert pick(B.BANDS[0], 0.1) == ["L", "M", "S"][:3] and pick(B.BANDS[2], 0.1) == ["T"]


def test_the_score_prefers_good_cheap_growing_companies_and_skips_what_banks_lack():
    n = 12
    x = pd.concat([B.public_at(B.statements(_q(f"T{i:02d}", net_income=10.0 + i, free_cash=8.0 + i, gross_profit=50.0 + i, ebitda=30.0 + i)), "2024-08-20") for i in range(n)])
    x["net_income_before"] = 40.0
    cap, sector = pd.Series(1000.0, index=x.index), pd.Series(["Technology"] * 6 + [B.FINANCIAL] * 6, index=x.index)
    p = B.parts(x, cap, pd.Series(np.arange(n, dtype=float), index=x.index), sector)
    assert p.loc["T05"].tolist() == [1, 1, 1, 1] and p.loc["T11", ["quality", "value", "momentum"]].tolist() == [1, 1, 1]
    assert p.loc["T00", "quality"] == pytest.approx(1 / 6) and p["quality"].between(0, 1).all()
    x.loc["T06":, ["gross_profit", "free_cash", "ebitda"]] = np.nan
    assert B.parts(x, cap, p["momentum"], sector).loc["T06":, "quality"].tolist() == p.loc["T06":, "quality"].tolist()


def test_weights_add_up_and_nothing_is_over_ten_percent():
    r = np.random.default_rng(0)
    t = [f"T{i}" for i in range(200)]
    cap, sector = pd.Series(np.exp(r.normal(24, 1, 200)), index=t), pd.Series(r.choice(list("abcde"), 200), index=t)
    w = B.hold(pd.Series(r.random(200), index=t), cap, sector, 45, set())
    assert len(w) == 45 and w.sum() == pytest.approx(1) and w.max() <= 0.1 + 1e-9

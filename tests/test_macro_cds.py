import io
import zipfile

import pandas as pd
import pytest
from barstore.macro import cds as C


def _zip(rows):
    d = pd.DataFrame(rows, columns=["UPI Underlier Name", "Expiration Date", "Spread-Leg 1", "Spread notation-Leg 1", "Action type", "Event type", "UPI FISN", "Execution Timestamp"])
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("x.csv", d.to_csv(index=False))
    return b.getvalue()


def _t(v, note=3, name="CDX.NA.IG", act="NEWT", fisn="NA/CDS Corp Idx", at="2026-12-23T15:00:00Z", exp="2031-12-20"):
    return [name, exp, v, note, act, "TRAD", fisn, at]


def test_the_median_of_real_new_trades_is_the_level():
    out = C.parse(_zip([_t(0.0056), _t(0.0057), _t(0.0058), _t(57.2, 1), _t(0.9), _t(0.02, act="MODI"), _t(0.03, fisn="NA/CDS Idx Swt"),
                        _t(0.01, at="2026-10-23T15:00:00Z"), _t(0.0035, exp="2029-12-20"),
                        *[_t(0.010578, name="CDX.NA.HY")] * 3]), "2026-12-23")
    got = {(r["index"], r.expiry): (round(r.level, 2), r.trades) for r in out.itertuples(index=False) for r in [pd.Series(r._asdict())]}
    assert got == {("CDX_IG", "2031-12-20"): (57.1, 4), ("CDX_HY", "2031-12-20"): (105.78, 3)}      # 2029 had one trade


def test_five_year_series_by_date():
    assert [C.on_the_run(d) for d in ("2026-03-19", "2026-03-20", "2026-09-19", "2026-09-20", "2026-12-24")] == \
        ["2030-12-20", "2031-06-20", "2031-06-20", "2031-12-20", "2031-12-20"]


def test_price_to_spread():
    assert C.spread_from_price(100, 0.05, 0.3, 0.045) == pytest.approx(500, abs=2)
    s = C.spread_from_price(105.78, 0.05, 0.3, 0.045)
    assert 340 < s < 375 and C.spread_from_price(103, 0.05, 0.3, 0.045) > s


def test_a_new_series_is_not_a_market_move():
    rows = [("2026-09-17", "2031-06-20", 50), ("2026-09-18", "2031-06-20", 51), ("2026-09-21", "2031-06-20", 52), ("2026-09-21", "2031-12-20", 58),
            ("2026-09-22", "2031-12-20", 57)]
    s = C.five_year(pd.DataFrame([dict(date=d, index="CDX_IG", expiry=e, level=float(v), trades=9) for d, e, v in rows]))["CDX_IG"]
    assert s.tolist() == [56, 57, 58, 57]


def test_update_asks_only_for_missing_days(tmp_path):
    asked = []

    def fetch(d):
        asked.append(d)
        return None if d == "2026-12-25" else pd.DataFrame([[d, "CDX_IG", "2031-12-20", 56.0, 9]], columns=C.COLUMNS)
    C.update(str(tmp_path), "2026-12-28", sessions=10, fetch=fetch)
    assert len(asked) == 10 and max(asked) == "2026-12-25"
    asked.clear()
    assert len(C.update(str(tmp_path), "2026-12-29", sessions=10, fetch=fetch)) == 10
    assert sorted(asked) == ["2026-12-25", "2026-12-28"]

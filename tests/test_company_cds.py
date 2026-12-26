import io
import zipfile

import pandas as pd
import pytest
from barstore.macro import company_cds as CC

COLS = ["Underlying Asset Name", "Underlier ID-Leg 1", "Spread-Leg 1", "Expiration Date", "Action type", "Execution Timestamp", "UPI FISN", "Spread notation-Leg 1", "Event type"]


def _zip(rows):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("x.csv", pd.DataFrame(rows, columns=COLS).to_csv(index=False))
    return b.getvalue()


def _t(name="Oracle Corporation", uid="6EC42L", sp=0.0383, exp="2031-12-20", act="NEWT", at="2026-12-23T15:00:00Z", fisn="NA/CDS Corp SN Sr"):
    return [name, uid, sp, exp, act, at, fisn, 3, "TRAD"]


def test_only_fresh_five_year_trades_with_a_spread():
    out = CC.parse(_zip([_t(), _t("US68389XBN49", "US68389XBN49;6EC42LAA1"), _t(sp=None), _t(exp="2028-12-20"), _t(act="MODI"),
                         _t(at="2026-11-01T15:00:00Z"), _t(fisn="NA/CDS Sov SN Sr"), _t(sp=0.95)]), "2026-12-23")
    assert out["spread"].tolist() == pytest.approx([383, 383]) and out["entity"].tolist() == ["6EC42L"] * 2 and out["name"].tolist() == ["Oracle Corporation", ""]


SEC = pd.DataFrame({"ticker": ["ORCL", "F", "AMZN", "LEN"], "name": ["Oracle Corporation", "Ford Motor Company", "Amazon.com Inc", "Lennar Corporation Class A"],
                    "type": "common", "market_cap": [4., 3., 2., 1.]})


def test_names_reach_tickers():
    names = [CC.key(n) for n in ("ORACLE CORP", "Ford Motor Credit Co LLC", "AMAZON.COM, INC.", "Lennar Corp", "Nobody Inc")]
    assert CC.tickers(names, SEC) == {"oracle": "ORCL", "ford motor credit": "F", "amazon com": "AMZN", "lennar": "LEN"}


def _quotes(name, now, month, quarter=None):
    days = [d.strftime("%Y-%m-%d") for d in pd.bdate_range(end="2026-12-24", periods=68)][::-1]
    base = [[d, "FILL01", "Filler", 50.0] for d in days]
    parts = [(1, now), (20, month), (60, quarter or [])]
    return pd.DataFrame(base + [[days[i], name[:6], name, float(v)] for i, vs in parts for v in vs], columns=CC.COLUMNS)


PX = pd.DataFrame({"ORCL": [100.0] * 30, "F": [100.0] * 29 + [80.0]})


def _one(q, name):
    return next((r for r in CC.companies(q, SEC, PX)["rows"] if r["name"] == name), None)


def test_worsening_and_whether_the_stock_has_reacted():
    r = _one(_quotes("Oracle Corp", [380, 386], [300, 310], [228, 230]), "Oracle Corp")
    assert r["spread"] == 383 and r["month"] == 78 and r["quarter"] == 154 and r["worse"] and r["quiet_stock"] and r["ticker"] == "ORCL"
    assert not _one(_quotes("Ford Motor Co", [200, 200], [150, 150]), "Ford Motor Co")["quiet_stock"]      # that stock fell 20%
    small = _one(_quotes("Oracle Corp", [54, 54], [50, 50]), "Oracle Corp")
    assert not small["worse"] and not small["better"]


def test_thin_or_contradictory_quotes_are_not_shown():
    assert _one(_quotes("Oracle Corp", [380], [300, 310]), "Oracle Corp") is None
    assert _one(_quotes("Oracle Corp", [100, 400], [300, 310]), "Oracle Corp") is None
    q = _quotes("Oracle Corp", [33, 33], [2375, 2375])
    assert _one(q, "Oracle Corp") is None and CC.companies(q, SEC, PX)["contradictory"] == 1
    assert _one(_quotes("Oracle Corp", [380, 386], [300]), "Oracle Corp")["month"] is None


def test_a_rise_that_is_already_easing_is_not_worsening():
    r = _one(_quotes("Oracle Corp", [126, 126], [150, 150], [88, 88]), "Oracle Corp")
    assert r["quarter"] == 38 and not r["worse"] and r["better"]


def test_renamed_and_oddly_written_companies():
    s = pd.DataFrame({"ticker": ["MAR", "WFRD"], "name": ["Marriott International - Class A Common Stock", "Weatherford International plc - Ordinary shares"], "type": "common", "market_cap": [2., 1.]})
    names = [CC.key(n) for n in ("Marriott International Inc/MD", "Weatherford International Ltd.", "Dell Inc")]
    assert list(CC.tickers(names, s).values()) == ["MAR", "WFRD", "DELL"]


def test_a_stock_that_stopped_trading_gets_no_ticker():
    r = _one(_quotes("Amazon.com Inc", [200, 200], [150, 150]), "Amazon.com Inc")      # no recent prices for it
    assert r["worse"] and r["ticker"] is None and r["stock_month"] is None

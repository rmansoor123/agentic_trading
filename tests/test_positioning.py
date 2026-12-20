import io
import zipfile

import pandas as pd
import pytest

from barstore.macro import positioning as P


def test_parse_dix_stamps_next_session():
    df = P.parse_dix("date,price,dix,gex\n2026-12-18,7301.3,0.47,8.5e9\n")
    dix = df[df.series == "DIX"].iloc[0]
    assert dix.value == pytest.approx(0.47) and dix.available == "2026-12-21"   # Fri -> Mon
    assert set(df.series) == {"DIX", "GEX"}


def _zip(csv: str) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("FinFutYY.txt", csv)
    return b.getvalue()


def test_tff_net_share_of_open_interest_used_next_monday():
    head = ("Market_and_Exchange_Names,Report_Date_as_YYYY-MM-DD,CFTC_Contract_Market_Code,"
            "Open_Interest_All,Asset_Mgr_Positions_Long_All,Asset_Mgr_Positions_Short_All,"
            "Lev_Money_Positions_Long_All,Lev_Money_Positions_Short_All\n")
    rows = ('"E-MINI S&P 500",2026-12-15,13874A,1000,500,200,100,300\n'
            '"OTHER",2026-12-15,999999,10,1,1,1,1\n')
    s = P.tff_series(P.parse_tff(_zip(head + rows)))
    am = s[s.series == "COT_ES_ASSETMGR_NET"].iloc[0]
    lev = s[s.series == "COT_ES_LEVFUND_NET"].iloc[0]
    assert am.value == pytest.approx(0.3) and lev.value == pytest.approx(-0.2)
    assert am.available == "2026-12-21"          # Tuesday report -> following Monday
    assert len(s) == 2


def test_late_inputs_stay_out_of_the_fallback_composite():
    import numpy as np
    from barstore.macro import lab as ml
    z = pd.DataFrame({c: np.ones(3) for c in ml.MACRO_INPUTS})
    z["gex"] = -100.0                              # would swing an all-input average
    res = pd.DataFrame({"input": list(ml.MACRO_INPUTS), "target": "SPY", "horizon": 21,
                        "t_train": 0.0})
    comp, sel = ml.composite(z, res)
    assert sel == [] and np.isfinite(comp).all() and abs(comp.iloc[0]) <= 1.0

import datetime as dt

import pandas as pd
import pytest

from barstore.flow import finra

SAMPLE = """Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market
20261218|A|292112.651424|41|502706.418988|B,Q,N
20261218|BF/B|344241.325472|19|695943.798848|B,Q,N
20261218|ZYN|15441|2823|39716.683219|Q,N
"""


def test_parse_regsho_normalises_symbols_and_dates():
    df = finra.parse_regsho(SAMPLE)
    assert list(df.columns) == finra.SHORT_VOLUME_COLUMNS
    assert df["date"].unique().tolist() == ["2026-12-18"]
    assert df["ticker"].tolist() == ["A", "BF-B", "ZYN"]
    assert df.loc[0, "short_volume"] == pytest.approx(292112.651424)
    assert df.loc[2, "finra_volume"] == pytest.approx(39716.683219)


def test_parse_regsho_old_format_without_exempt_column():
    old = "Date|Symbol|ShortVolume|TotalVolume|Market\n20180801|AA|100|400|Q\n"
    df = finra.parse_regsho(old)
    assert df.loc[0, "short_volume"] == 100 and pd.isna(df.loc[0, "short_exempt_volume"])


def test_parse_regsho_rejects_non_file():
    with pytest.raises(ValueError):
        finra.parse_regsho("<html>AccessDenied</html>")


def test_regsho_url():
    assert finra.regsho_url("2026-12-18").endswith("CNMSshvol20261218.txt")


def test_store_todo_skips_done_missing_and_pre_history(tmp_path):
    s = finra.ShortVolumeStore(str(tmp_path))
    s.write("2026-12-17", finra.parse_regsho(SAMPLE))
    s.mark_missing("2026-12-16", "no file")
    sessions = ["2018-07-31", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18"]
    assert s.todo(sessions) == ["2026-12-15", "2026-12-18"]
    # a missing day inside the retry window is asked for again (files can land late)
    assert s.todo(sessions, retry_missing_after="2026-12-16") == ["2026-12-15", "2026-12-16",
                                                                   "2026-12-18"]
    assert len(s.load(tickers=["A"])) == 1


def test_settlement_candidates_roll_back_to_business_days():
    # Nov 2026: the 15th is a Sunday -> Fri 13th; the 30th is a Monday
    assert finra.settlement_candidates(2026, 11, finra.weekday_business) == [
        dt.date(2026, 11, 13), dt.date(2026, 11, 30)]
    # Dec 2017: the 31st is a Sunday -> Fri 29th (FINRA's first settlement date)
    assert finra.settlement_candidates(2017, 12, finra.weekday_business)[1] == dt.date(2017, 12, 29)


def test_available_from_is_lag_sessions_after_settlement():
    sessions = [f"2026-12-{d:02d}" for d in (1, 2, 3, 4, 7, 8, 9, 10, 11, 14, 15, 16)]
    assert finra.available_from("2026-12-01", sessions, lag=8) == "2026-12-11"
    assert finra.available_from("2026-12-01", sessions, lag=1) == "2026-12-02"
    assert finra.available_from("2026-12-15", sessions, lag=8) is None


def test_parse_si_drops_otc_and_normalises():
    recs = [
        {"settlementDate": "2026-11-30", "symbolCode": "LSCC", "currentShortPositionQuantity": 5,
         "previousShortPositionQuantity": 4, "averageDailyVolumeQuantity": 2,
         "daysToCoverQuantity": 2.5, "marketClassCode": "NNM", "stockSplitFlag": None,
         "revisionFlag": None},
        {"settlementDate": "2026-11-30", "symbolCode": "AAALF", "currentShortPositionQuantity": 1,
         "previousShortPositionQuantity": 1, "averageDailyVolumeQuantity": 0,
         "daysToCoverQuantity": 999.99, "marketClassCode": "OTC", "stockSplitFlag": None,
         "revisionFlag": None},
    ]
    df = finra.parse_si(recs)
    assert df["ticker"].tolist() == ["LSCC"]
    assert df.loc[0, "short_interest"] == 5 and df.loc[0, "split_flag"] == ""


def test_si_request_names_the_partition():
    q = finra.si_request("2026-11-30", offset=5000)
    assert q["compareFilters"][0] == {"compareType": "EQUAL", "fieldName": "settlementDate",
                                      "fieldValue": "2026-11-30"}
    assert q["offset"] == 5000 and q["limit"] == finra.SI_PAGE

import pandas as pd

from barstore.lab.bounce import insider_signal_days

DAYS = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2026-01-05", periods=30)]


def _buy(filed, who="1", traded=None, shares=1000, code="P", rel="Officer", ticker="A"):
    return {"ticker": ticker, "txn_date": traded or filed, "filing_date": filed, "owner_cik": who, "relationship": rel,
            "code": code, "shares": shares, "price": 50.0}


def _run(rows, need=1):
    return insider_signal_days(pd.DataFrame({"i": [5], "ticker": ["A"]}), pd.DataFrame(rows), DAYS, need)["signal"].tolist()


def test_only_real_purchases_made_and_filed_after_the_drop_count():
    assert _run([_buy(DAYS[8])]) == [8]
    assert _run([_buy(DAYS[8], traded=DAYS[4])]) == []                       # bought before the drop
    assert _run([_buy(DAYS[16])]) == []                                      # too late
    assert _run([_buy(DAYS[8], shares=100), _buy(DAYS[8], code="S"), _buy(DAYS[8], rel="TenPercentOwner"), _buy(DAYS[8], ticker="B")]) == []
    assert _run([{**_buy(DAYS[8]), "txn_date": None}, _buy(DAYS[9])]) == [9]
    assert _run([_buy("2026-01-17")]) == [10]                                # a Saturday: Monday's session


def test_several_insiders_means_different_people():
    assert _run([_buy(DAYS[7]), _buy(DAYS[8]), _buy(DAYS[9], who="2")], need=2) == [9]
    assert _run([_buy(DAYS[7]), _buy(DAYS[8])], need=2) == []

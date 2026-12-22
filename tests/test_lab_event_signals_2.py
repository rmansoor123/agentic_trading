# tests/test_lab_event_signals_2.py
import math

import numpy as np
import pandas as pd
import pytest

from barstore.events.tables import TABLES, EventStore
from barstore.lab.event_signals import (EVENT_COLUMNS, EventTables, add_event_signals,
                                        add_insider_signals, add_sentiment_signals,
                                        distinct_active, load_event_tables)

SESS = pd.bdate_range("2024-01-01", "2024-03-29").strftime("%Y-%m-%d").to_numpy()
INS_COLS = TABLES["insider"][0]


def _bench():
    return pd.DataFrame({"date": SESS, "open": 100.0, "close": 100.0})


def _panel(tickers=("A", "B", "C")):
    return pd.concat([pd.DataFrame({"ticker": t, "date": SESS, "close": 10.0,
                                    "raw_close": 10.0, "volume": 100_000.0})
                      for t in tickers], ignore_index=True)


def _ins(rows):
    return pd.DataFrame([[t, f, f, o, "x", "Officer", c, sh, px] for t, f, o, c, sh, px in rows],
                        columns=INS_COLS)


def test_distinct_active_merges_overlapping_spans_per_owner():
    keys = pd.DataFrame({"ticker": "A", "date": ["2024-01-04", "2024-01-05", "2024-01-12",
                                                 "2024-02-04", "2024-02-09", "2024-02-10"]})
    ev = pd.DataFrame({"ticker": "A", "owner": ["1", "1", "2"],
                       "date": ["2024-01-05", "2024-01-10", "2024-01-12"]})
    # owner 1 active [01-05, 02-09), owner 2 active [01-12, 02-11)
    assert distinct_active(keys, ev, days=30).tolist() == [0, 1, 2, 2, 1, 1]


def test_insider_signals():
    ins = _ins([("A", "2024-01-05", "1", "P", 10_000, 10.0),
                ("A", "2024-01-10", "1", "P", 5_000, 10.0),
                ("A", "2024-01-20", "2", "P", 1_000, 10.0),      # Saturday -> read Monday 01-22
                ("A", "2024-01-22", "1", "S", 20_000, 10.0),
                ("A", "2024-01-22", "3", "G", 99_000, 10.0)])    # not P/S: ignored
    out = add_insider_signals(_panel(), ins, _bench(), covered={"A", "B"})
    a = out[out["ticker"] == "A"].set_index("date")
    assert a.loc["2024-01-19", "insider_buyers_30"] == 1
    assert a.loc["2024-01-19", "insider_net_buy_90"] == pytest.approx(150_000 / 2e7)
    assert a.loc["2024-01-22", "insider_buyers_30"] == 2
    assert a.loc["2024-01-22", "insider_net_buy_90"] == pytest.approx(-40_000 / 2e7)
    assert a.loc["2024-02-09", "insider_buyers_30"] == 1     # owner 1's last buy left the window
    assert a.loc["2024-02-09", "insider_buyers_90"] == 2
    assert math.isnan(a.loc["2024-01-05", "insider_net_buy_90"])   # < 15 sessions of volume
    b = out[out["ticker"] == "B"]
    assert (b["insider_buyers_90"] == 0).all() and (b["insider_buyers_30"] == 0).all()
    assert b["insider_net_buy_90"].isna().all()      # covered, no insider activity: unranked
    c = out[out["ticker"] == "C"]
    assert c[["insider_buyers_30", "insider_buyers_90", "insider_net_buy_90"]].isna().all().all()


def test_sentiment_signals():
    sent = pd.DataFrame([["A", "2024-01-06", 2, 0.5],       # Saturday -> Monday 01-08
                         ["A", "2024-01-09", 1, -0.4]], columns=TABLES["sentiment"][0])
    out = add_sentiment_signals(_panel(), sent, _bench(), covered={"A", "B"},
                                start="2024-01-03")
    a = out[out["ticker"] == "A"].set_index("date")
    assert a.loc["2024-01-09", "news_tone_7d"] == pytest.approx((2 * 0.5 - 0.4) / 3)
    assert a.loc["2024-01-09", "news_attention"] == pytest.approx(math.log(4.0))
    assert math.isnan(a.loc["2024-01-17", "news_tone_7d"])
    assert a.loc["2024-01-17", "news_attention"] == pytest.approx(math.log(1 / (1 + 3 * 7 / 60)))
    assert math.isnan(a.loc["2024-01-02", "news_attention"])       # before `start`
    b = out[out["ticker"] == "B"].set_index("date")
    assert b.loc["2024-01-17", "news_attention"] == pytest.approx(0.0)
    assert math.isnan(b.loc["2024-01-17", "news_tone_7d"])
    assert out.loc[out["ticker"] == "C", ["news_tone_7d", "news_attention"]].isna().all().all()


def test_load_event_tables(tmp_path):
    assert load_event_tables(str(tmp_path)) is None
    es = EventStore(str(tmp_path))
    es.upsert("insider", _ins([("A", "2024-01-05", "1", "P", 10.0, 1.0)]))
    es.mark_covered("insider", ["A"])
    ev = load_event_tables(str(tmp_path))
    assert len(ev.insider) == 1 and ev.earnings.empty and ev.sentiment.empty
    assert ev.insider_covered == {"A"} and ev.sentiment_covered == set()


def test_add_event_signals_adds_every_column_and_keeps_rows():
    p = _panel()
    ev = EventTables(earnings=pd.DataFrame(columns=TABLES["earnings"][0]),
                     insider=_ins([]), sentiment=pd.DataFrame(columns=TABLES["sentiment"][0]),
                     insider_covered={"A"}, sentiment_covered=set())
    out = add_event_signals(p.copy(), ev, _bench())
    assert len(out) == len(p)
    assert set(EVENT_COLUMNS) <= set(out.columns) and len(EVENT_COLUMNS) == 11
    assert out[["ticker", "date"]].equals(p[["ticker", "date"]])


def test_add_event_signals_ignores_tickers_not_in_panel():
    p = _panel(("A", "B"))
    base = _ins([("A", "2024-01-05", "1", "P", 10_000, 10.0)])
    extra = _ins([("A", "2024-01-05", "1", "P", 10_000, 10.0),
                  ("Z", "2024-01-05", "9", "P", 50_000, 10.0)])
    sent = pd.DataFrame([["A", "2024-01-09", 1, 0.2], ["Z", "2024-01-09", 5, 0.9]],
                        columns=TABLES["sentiment"][0])
    earn = pd.DataFrame(columns=TABLES["earnings"][0])

    def run(ins, s):
        ev = EventTables(earnings=earn, insider=ins, sentiment=s,
                         insider_covered={"A", "Z"}, sentiment_covered={"A", "Z"})
        return add_event_signals(p.copy(), ev, _bench())

    with_z = run(extra, sent)
    without_z = run(base, sent[sent["ticker"] == "A"])
    pd.testing.assert_frame_equal(with_z, without_z)


def test_load_event_tables_reads_splits_from_corporate_actions(tmp_path):
    from barstore.store.barstore import BarStore
    BarStore(str(tmp_path)).write_corporate_actions(pd.DataFrame(
        [["A", "2024-06-03", "split", 4.0], ["A", "2024-03-01", "dividend", 0.5]],
        columns=["ticker", "ex_date", "type", "value"]))
    EventStore(str(tmp_path)).upsert("insider", _ins([("A", "2024-01-05", "1", "P", 1.0, 1.0)]))
    ev = load_event_tables(str(tmp_path))
    assert ev.splits[["ticker", "ex_date", "value"]].values.tolist() == [["A", "2024-06-03", 4.0]]


def test_add_event_signals_uses_the_split_table():
    p = _panel(("A",))
    earn = pd.DataFrame([["A", "2024-01-15", "2023-12-31", "before", 1.5, 1.0]],
                        columns=TABLES["earnings"][0])

    def run(splits):
        ev = EventTables(earnings=earn, insider=_ins([]),
                         sentiment=pd.DataFrame(columns=TABLES["sentiment"][0]),
                         splits=splits)
        return add_event_signals(p.copy(), ev, _bench()).set_index("date")

    s = pd.DataFrame([["A", "2024-03-01", 2.0]], columns=["ticker", "ex_date", "value"])
    assert run(s).loc["2024-01-16", "eps_surprise_price"] == pytest.approx(0.5 / 5.0)
    assert EventTables(earnings=earn, insider=_ins([]), sentiment=earn).splits.empty


def test_insider_net_buy_is_nan_without_activity_and_negative_for_a_sale():
    ins = _ins([("A", "2024-01-10", "1", "S", 10_000, 10.0)])
    out = add_insider_signals(_panel(("A", "B")), ins, _bench(), covered={"A", "B"})
    a = out[out["ticker"] == "A"].set_index("date")
    assert a.loc["2024-02-01", "insider_net_buy_90"] == pytest.approx(-100_000 / 2e7)
    assert math.isnan(a.loc["2024-01-09", "insider_net_buy_90"])   # before the filing
    assert (a["insider_buyers_90"] == 0).all()
    assert out.loc[out["ticker"] == "B", "insider_net_buy_90"].isna().all()


def test_buyers_without_a_cik_are_told_apart_by_name():
    ins = pd.DataFrame([["A", "2024-01-10", "2024-01-10", "", "Jane Doe", "Director", "P",
                         100.0, 10.0],
                        ["A", "2024-01-11", "2024-01-11", "", "John Roe", "Officer", "P",
                         100.0, 10.0],
                        ["A", "2024-01-12", "2024-01-12", "", "Jane Doe", "Director", "P",
                         100.0, 10.0]], columns=INS_COLS)
    out = add_insider_signals(_panel(("A",)), ins, _bench(), covered={"A"})
    assert out.set_index("date").loc["2024-01-15", "insider_buyers_30"] == 2

import pandas as pd
import pytest

import update_ledger as ul
from barstore.store.barstore import BarStore
from demo_data import generate_demo_store


def test_outcome_inputs_use_adjusted_bars_and_rebased_levels(tmp_path):
    d = str(tmp_path / "data")
    generate_demo_store(d, seed=4, years=2)
    store = BarStore(d)
    ca = store._read_table("corporate_actions")
    split = ca[ca["type"] == "split"].iloc[0]
    t, ex = split["ticker"], split["ex_date"]
    raw = store.history(t, "0000-01-01", "9999-12-31", as_of="9999-12-31", adjusted=False)
    as_of = raw[raw["date"] < ex]["date"].iloc[-3]          # a lead 3 sessions before the split
    px = float(raw[raw["date"] == as_of]["close"].iloc[0])
    journal = pd.DataFrame([{"as_of": as_of, "ticker": t, "entry": px, "stop": px * 0.97,
                             "target": px * 1.09}])
    j, by_ticker, _ = ul.outcome_inputs(store, journal)
    bars = by_ticker[t]
    assert bars["date"].iloc[-1] == raw["date"].iloc[-1]
    assert bars["date"].iloc[0] <= as_of
    # bars are split-adjusted: no -50% gap across the ex-date
    across = bars[bars["date"] >= ex]["close"].iloc[0] / bars[bars["date"] < ex]["close"].iloc[-1]
    assert across > 0.7
    assert j.loc[0, "entry"] == pytest.approx(px / float(split["value"]))


def test_outcome_inputs_trade_bars_are_split_only(tmp_path):
    d = str(tmp_path / "data")
    generate_demo_store(d, seed=4, years=2)
    store = BarStore(d)
    ca = store._read_table("corporate_actions")
    div = ca[ca["type"] == "dividend"].sort_values("ex_date").iloc[-1]
    split = ca[ca["type"] == "split"].iloc[0]
    rows = []
    for t, ex in ((div["ticker"], div["ex_date"]), (split["ticker"], split["ex_date"])):
        raw = store.history(t, "0000-01-01", "9999-12-31", as_of="9999-12-31",
                            adjusted=False)
        as_of = raw[raw["date"] < ex]["date"].iloc[-3]
        px = float(raw[raw["date"] == as_of]["close"].iloc[0])
        rows.append({"as_of": as_of, "ticker": t, "entry": px, "stop": px * 0.97,
                     "target": px * 1.09})
    journal = pd.DataFrame(rows)
    j, by_ticker, trade_by_ticker = ul.outcome_inputs(store, journal)
    assert set(trade_by_ticker) == set(by_ticker)

    # Dividend ticker: horizon bars are total-return adjusted, trade bars are not.
    t = div["ticker"]
    raw = store.history(t, "0000-01-01", "9999-12-31", as_of="9999-12-31", adjusted=False)
    tb = trade_by_ticker[t].set_index("date")["close"]
    assert tb.loc[div["ex_date"]:].equals(raw.set_index("date")["close"].loc[div["ex_date"]:])
    pre = raw[raw["date"] < div["ex_date"]]["date"].iloc[-1]
    assert tb.loc[pre] == pytest.approx(float(raw.set_index("date").loc[pre, "close"]))
    assert by_ticker[t].set_index("date")["close"].loc[pre] < tb.loc[pre]
    end = by_ticker[t]["date"].iloc[-1]
    start = by_ticker[t]["date"].iloc[0]
    pd.testing.assert_frame_equal(by_ticker[t], store.history(t, start, end, as_of=end))

    # Split ticker: trade bars are split-adjusted (no -50% gap across the ex-date).
    t, ex = split["ticker"], split["ex_date"]
    tb = trade_by_ticker[t]
    across = tb[tb["date"] >= ex]["close"].iloc[0] / tb[tb["date"] < ex]["close"].iloc[-1]
    assert across > 0.7


def test_every_lab_universe_is_journaled_as_its_own_book(tmp_path):
    import os
    got = {os.path.basename(p): s for p, s in ul.lead_sources(str(tmp_path))}
    assert got == {"leads_by_bucket.parquet": "legacy", "lab_leads.parquet": "lab",
                   "lab_leads_large.parquet": "lab_large"}

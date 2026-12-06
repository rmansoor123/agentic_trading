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
    j, by_ticker = ul.outcome_inputs(store, journal)
    bars = by_ticker[t]
    assert bars["date"].iloc[-1] == raw["date"].iloc[-1]
    assert bars["date"].iloc[0] <= as_of
    # bars are split-adjusted: no -50% gap across the ex-date
    across = bars[bars["date"] >= ex]["close"].iloc[0] / bars[bars["date"] < ex]["close"].iloc[-1]
    assert across > 0.7
    assert j.loc[0, "entry"] == pytest.approx(px / float(split["value"]))

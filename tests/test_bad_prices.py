import numpy as np
import pandas as pd

from barstore.lab.bad_prices import split_dates, why_bad

D = ["2026-06-12", "2026-06-15", "2026-06-16", "2026-06-17"]
SPLIT = split_dates(pd.DataFrame({"ticker": ["A"], "type": ["split"], "ex_date": ["2026-06-16"], "value": [0.05]}))["A"]


def test_a_late_recorded_split_is_caught_and_a_real_squeeze_is_not():
    o, c, v = [54, 1112, 54, 54], [54, 1076, 54, 54], [9, 9, 9, 9]
    assert why_bad(D, o, c, v, SPLIT) == "split" == why_bad(np.array(D), o, c, v, SPLIT)
    assert why_bad(D, o, c, v, []) is None                                  # huge, but nothing says it is wrong
    assert why_bad(D, [54, 160, 150, 140], [54, 155, 150, 140], v, SPLIT) is None    # 3x next to a 1:20 split: not that split
    assert why_bad(D, o, c, [9, 0, 9, 9], []) == "no volume"
    assert why_bad(D, [54, 55, 56, 57], [54, 55, 56, 57], [9, 0, 9, 9], SPLIT) is None

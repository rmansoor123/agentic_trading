import numpy as np
import pandas as pd
import pytest

from barstore.registry import contribution as K


def prices(**total):
    """Steady growth to 1 + total over 63 sessions."""
    return pd.DataFrame({k: (1 + v) ** (np.arange(64) / 63) for k, v in total.items()})


def test_size_is_not_strength():
    c = prices(BIG=.05, SMALL=.40, FLAT=-.02)
    w = pd.Series({"BIG": .90, "SMALL": .05, "FLAT": .05})
    x = K.table(c, w)["rows"]
    assert x.loc["BIG", "contribution"] > x.loc["SMALL", "contribution"]                 # the largest contributor
    assert x.loc["BIG", "beyond"] < 0 < x.loc["SMALL", "beyond"]                         # but only because of its weight
    assert x["beyond"].sum() == pytest.approx(0, abs=1e-12) and x.loc["SMALL", "kind"] == "lasting"


def test_parts_add_up_to_the_index_and_weights_go_back():
    c = prices(A=1.0, B=0.0)
    t = K.table(c, pd.Series({"A": .5, "B": .5}))
    assert t["ret"] == pytest.approx(1 / 3) and t["rows"]["contribution"].sum() == pytest.approx(t["ret"])      # A was a third of it then


def test_kinds():
    assert [K.kind(m) for m in ([1, 1, 1], [1, -1, -1], [-1, 1, 1], [-1, -1, -1], [1, -1, 1])] == ["lasting", "new", "fading", "behind", "mixed"]


def test_page_is_plain_json():
    import json
    rng = np.random.default_rng(1)
    c = prices(**{f"S{i}": float(v) for i, v in enumerate(rng.normal(0, .1, 60))})
    p = K.page(K.table(c, pd.Series(1 / 60, c.columns)), {}, "2026-12-31", "2026-10-01")
    json.dumps(p, allow_nan=False)
    assert len(p["rows"]) >= 40 and len(p["words"]) == 3

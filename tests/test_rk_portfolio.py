import numpy as np
import pandas as pd
import pytest

from barstore.rk import index as X, portfolio as F

DAYS = [str(d.date()) for d in pd.bdate_range("2026-10-01", "2027-02-10")]


def _ret():
    rng = np.random.default_rng(0)
    return pd.DataFrame(rng.normal(0, 0.01, (len(DAYS), 3)), index=DAYS, columns=list("ABC"))


def test_live_days_continue_the_tested_index_exactly():
    ret, rows = _ret(), {DAYS.index("2026-11-30"): pd.Series({"A": 0.6, "B": 0.4}), DAYS.index("2026-12-31"): pd.Series({"B": 0.5, "C": 0.5})}
    whole = X.index_returns(ret, rows)
    journal = pd.concat([F.journal_rows(DAYS[i], {("I", "index"): w.to_dict()}) for i, w in rows.items()])
    got = F.go_on(whole[whole.index <= F.LIVE_FROM], journal, ret)
    pd.testing.assert_series_equal(got, whole, check_names=False)


def test_a_past_month_is_never_rewritten():
    a = F.journal_rows("2026-11-30", {("I", "index"): {"A": 1.0}})
    assert len(F.add(a, F.journal_rows("2026-12-31", {("I", "index"): {"B": 1.0}}))) == 2
    with pytest.raises(ValueError):
        F.add(a, F.journal_rows("2026-11-30", {("I", "index"): {"B": 1.0}}))


def test_a_new_month_is_due_only_once_it_is_over():
    dec = [d for d in DAYS if d <= "2026-12-31"]
    assert F.due(dec, "2026-11-30") is None and F.due([d for d in DAYS if d <= "2027-01-01"], "2026-11-30") == "2026-12-31" and F.due(DAYS, "2027-01-29") is None


def test_figures_and_drifted_weights():
    r = pd.Series(0.0, index=DAYS)
    r["2026-12-24"], r["2026-12-28"], r["2027-01-04"] = 0.10, 0.02, 0.05
    f = F.figures(r, r * 0)
    assert f["live"]["ret"] == pytest.approx(1.02 * 1.05 - 1) and f["ytd"]["ret"] == pytest.approx(0.05) and f["years_ahead"] == 1 and f["years_counted"] == 1
    ret = pd.DataFrame(0.0, index=DAYS, columns=["A", "B"])
    ret.loc["2026-12-01", "A"], ret.loc["2026-12-02", "A"] = 5.0, 1.0            # the first is before the weights take effect
    h = F.holdings(pd.Series({"A": 0.5, "B": 0.5}), ret, "2026-11-30")
    assert h.loc["A", "weight"] == pytest.approx(2 / 3) and h.loc["A", "since"] == pytest.approx(1.0)

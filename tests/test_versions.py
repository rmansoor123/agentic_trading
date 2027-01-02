"""Phase 8.1: a forward record counts only for the versions it was made with."""
import pandas as pd

from barstore.trade import promote as P, versions as V
import test_promotion as T


def test_no_file_changes_without_a_decision_about_its_version():
    wrong = {k: V.mark(k) for k in V.FILES if V.mark(k) != V.MARKS.get(k)}
    assert not wrong, f"changed files: raise trade/versions.py NOW if results can change, then set MARKS to {wrong}"
    assert set(V.NOW) == {*V.FILES, "benchmark"}


def test_records_of_other_versions_are_not_counted():
    seen = pd.DataFrame({"id": ["a", "b", "c"], "ticker": ["A", "B", "C"], "first": ["d0", "d0", "d1"], "strategy": "s", "main": "p", "h": 1, "versions": [V.text(), "older", None]})
    ev = pd.DataFrame([{"id": i, "plan": "p", "what": w, "net": n} for i in "abc" for w, n in (("opened", None), ("closed", .01))])
    days = [f"d{i}" for i in range(9)]
    assert P.record(seen, ev, days, "s")["seen"] == 3 and P.record(seen, ev, days, "s", V.text())["seen"] == 1
    assert P.record(seen.drop(columns="versions"), ev, days, "s", V.text())["seen"] == 0              # unknown is not the same

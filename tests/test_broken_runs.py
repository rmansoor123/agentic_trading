"""Phase 8.1: a run that stops in the middle of writing leaves no trace in the accounts. Every step of the writing is stopped once, the evening is run again several times, and the result is the one of a run that was never stopped."""
import json
import os
import shutil

import numpy as np
import pandas as pd
import pytest

from barstore.trade import commit as C, ledger as L, paper as P
from test_account_truth import N0, days, go, leads, world
import test_paper_trades as TP


class Killed(BaseException):
    pass


PATHS = {"AAA": [100.0] * 5 + [103.0, 106.0, 109.0, 112.0, 110.0], "BBB": [50.0] * 10, "CCC": [20.0] * 6 + [19.0] * 4}
WHAT = [("AAA", "buy", 5, 3), ("BBB", "buy", 5, 4), ("CCC", "short", 5, 3), ("BBB", "short", 10, 5)]


def books(home, upto, first=4):
    for n in range(first, upto + 1):
        W = world(PATHS, n)
        s = leads(world(PATHS), WHAT)
        go(home, W, s[s["first"] <= str(W.days[-1])])


def journal(home, upto, first=5):
    for n in range(first, upto + 1):
        W = TP.world({"AAA": [*[100.0] * 7, 97, 92, 85, 85, 85], "BBB": TP.FLAT[:12]}, n)
        q = TP.rows(W, TP.A_, TP.S_) if n < 8 else TP.rows(W)
        TP.run(home, W, q)


def content(home, tables):
    return {n: C.read(home, n).to_json() for n in tables if C.read(home, n) is not None}


def stop_at(monkeypatch, n, where):
    """The n-th call of a step of the writing ends the run: before it happened, or right after."""
    count, real = [0], {"replace": os.replace, "fsync": os.fsync}

    def wrap(k):
        def f(*a):
            count[0] += 1
            if count[0] == n and where == "before":
                raise Killed
            r = real[k](*a)
            if count[0] == n and where == "after":
                raise Killed
            return r
        return f
    for k in real:
        monkeypatch.setattr(C.os, k, wrap(k))
    return count


@pytest.mark.parametrize("run, module, last", [(books, L, 4), (books, L, 7), (journal, P, 5), (journal, P, 9)])
def test_stopped_at_every_step_and_started_again(tmp_path, monkeypatch, run, module, last):
    first = 4 if run is books else 5
    run(tmp_path / "whole", last)
    want = content(tmp_path / "whole", module.TABLES)
    if last > first:
        run(tmp_path / "base", last - 1)
    steps = None
    for where in ("before", "after"):
        n = 0
        while True:
            n += 1
            home = tmp_path / f"{where}{n}"
            if last > first:
                shutil.copytree(tmp_path / "base", home)
            with monkeypatch.context() as m:
                count = stop_at(m, n, where)
                try:
                    run(home, last, last)
                    stopped = False
                except Killed:
                    stopped = True
            if not stopped:
                break
            log = C.log(home)
            assert all(x["as_of"] <= str(days(last)[-1]) for x in log)
            for _ in range(3):
                run(home, last, last)
            assert content(home, module.TABLES) == want and module.faults(home) == []
        steps = n - 1
        assert steps >= 9 and count[0] == steps                                # three files and the log, each synced, placed, and its folder synced


def test_the_audits_case(tmp_path):
    """Files of an evening are there, its line is not: the money of the start was counted twice ($400,000)."""
    books(tmp_path, 4)
    (tmp_path / C.LOG).unlink()
    books(tmp_path, 4)
    q = L.equity(tmp_path)
    assert len(q) == 3 and q["equity"].tolist() == [N0] * 3
    assert len(list((tmp_path / "orphans").rglob("*.parquet"))) == 4            # kept aside, not deleted
    books(tmp_path, 8, 5)
    assert L.entries(tmp_path).query("what == 'start'")["account"].is_unique and L.unbroken(tmp_path)


def test_left_behind_files_are_not_read_and_are_reported(tmp_path):
    books(tmp_path, 6)
    want = content(tmp_path, L.TABLES)
    d = days(7)[-1]
    x = pd.read_parquet(tmp_path / f"entries/{days(6)[-1]}.parquet")
    x.to_parquet(tmp_path / f"entries/{d}.parquet")
    (tmp_path / "equity" / f"{d}.parquet.tmp").write_bytes(b"half a file")
    assert content(tmp_path, L.TABLES) == want and not L.unbroken(tmp_path) and len(L.faults(tmp_path)) == 2
    books(tmp_path, 7, 7)
    assert L.unbroken(tmp_path) and C.log(tmp_path)[-1]["set_aside"] == [f"entries/{d}.parquet", f"equity/{d}.parquet.tmp"]


def test_a_log_line_cut_off_in_the_middle(tmp_path):
    books(tmp_path, 6)
    f = tmp_path / C.LOG
    with open(f, "a") as h:
        h.write('{"as_of": "2027-01-1')
    assert len(C.log(tmp_path)) == 3 and not L.unbroken(tmp_path)
    books(tmp_path, 7, 7)
    assert L.unbroken(tmp_path) and len(C.log(tmp_path)) == 4


@pytest.mark.parametrize("harm", ["gone", "unreadable", "changed", "line"])
def test_nothing_is_added_to_a_damaged_book(tmp_path, harm):
    books(tmp_path, 6)
    f = tmp_path / f"entries/{days(5)[-1]}.parquet"
    if harm == "gone":
        f.unlink()
    elif harm == "unreadable":
        f.write_bytes(f.read_bytes()[:100])
    elif harm == "changed":
        x = pd.read_parquet(f)
        x.loc[0, "cash"] += 1
        x.to_parquet(f, index=False)
    else:
        rows = (tmp_path / C.LOG).read_text().splitlines()
        (tmp_path / C.LOG).write_text("\n".join([rows[0], *rows[2:]]) + "\n")
    was = (tmp_path / C.LOG).read_bytes()
    assert not L.unbroken(tmp_path)
    with pytest.raises(C.Broken):
        books(tmp_path, 7, 7)
    assert (tmp_path / C.LOG).read_bytes() == was


def forge(home, name, day, change):
    """A book whose files and log agree, and whose money does not."""
    f = home / name / f"{day}.parquet"
    change(pd.read_parquet(f)).to_parquet(f, index=False)
    rows, out = (home / C.LOG).read_text().splitlines(), []
    import hashlib
    for r in rows:
        x = json.loads(r)
        if x["as_of"] == day:
            x[name] = C.fingerprint(pd.read_parquet(f))
        x["before"] = hashlib.sha256(out[-1].encode()).hexdigest()[:16] if out else None
        out.append(json.dumps(x))
    (home / C.LOG).write_text("\n".join(out) + "\n")


@pytest.mark.parametrize("what", ["start", "filled", "sold"])
def test_the_same_money_fill_or_sale_is_never_counted_twice(tmp_path, what):
    books(tmp_path, 10)
    e = L.entries(tmp_path)
    day = e.loc[e["what"] == what, "known_on"].iloc[0]
    forge(tmp_path, "entries", day, lambda x: pd.concat([x, x[x["what"] == what].head(1)], ignore_index=True))
    assert C.faults(tmp_path, L.TABLES) == [] and any("twice" in x for x in L.faults(tmp_path))


def test_equity_that_does_not_follow_from_the_entries_is_found(tmp_path):
    books(tmp_path, 7)
    forge(tmp_path, "equity", days(6)[-1], lambda x: x.assign(equity=x["equity"] + 1000))
    assert any("equity is" in x for x in L.faults(tmp_path))
    with pytest.raises(C.Broken):
        books(tmp_path, 8, 8)


def test_two_runs_at_once(tmp_path):
    with C.only_one(tmp_path), pytest.raises(C.Broken):
        books(tmp_path, 4)
    books(tmp_path, 4)


def test_a_corrected_fill_of_a_holding_keeps_the_sum_of_its_parts(tmp_path):
    paths = {"AAA": [100.0] * 4 + [102.0] * 10}
    now = leads(world(paths, 4), [("AAA", "buy", 10, 3)])
    for n in (4, 5, 6):
        go(tmp_path, world(paths, n), now)
    other = world(paths, 7)
    other.a["open"] = np.where(np.arange(7)[:, None] == 4, 100.5, other.a["open"]).astype("float32")
    go(tmp_path, other, now)
    e = L.entries(tmp_path).query("account == 'buy' and what == 'corrected'")
    assert len(e) == 1 and e["cash"].item() == pytest.approx(-20, abs=.01) and L.faults(tmp_path) == []
    q = L.equity(tmp_path).query("account == 'buy'").iloc[-1]
    assert q["equity"] == pytest.approx(N0 + q["realized"] + q["unrealized"] - q["fees"] + q["corrected"], abs=.01)


def test_candidates_are_frozen_with_their_rank_and_order(tmp_path):
    """Ranked first on the board means asked for first; the whole list is kept with what became of each."""
    W = world({k: [100.0] * 6 for k in "ABC"}, 5)
    s = leads(W, [("A", "buy", 5, 4, .1), ("B", "buy", 5, 4, .4), ("C", "buy", 5, 4, .5)]).assign(ready=["ready", "forming", "ready"], rank=[2, 3, 1], of=3, usable=0)
    s.loc[2, "class"] = "research"
    go(tmp_path, W, s)
    c = L.candidates(tmp_path)
    assert c.query("account == 'buy'")["ticker"].tolist() == ["A", "B"] and c.query("account == 'buy all'")["ticker"].tolist() == ["A", "B", "C"]
    assert set(c["what"]) == {"decided"} and c["rank"].notna().all() and c["place"].tolist() == [1, 2, 1, 2, 3]

import json

import pytest

from barstore.intraday.watchlist_store import WatchlistFull, WatchlistStore


def _seed(tmp_path, tickers, group="stocks"):
    p = tmp_path / "seed.json"
    p.write_text(json.dumps({"cap": 50, "symbols": [{"ticker": t, "group": group} for t in tickers]}))
    return str(p)


def test_reads_the_seed_until_the_first_edit(tmp_path):
    seed = _seed(tmp_path, ["SPY", "QQQ"], group="indices")
    s = WatchlistStore(str(tmp_path / "data" / "live_watchlist.json"), seed_path=seed)
    assert s.tickers() == ["SPY", "QQQ"]
    assert s.items()[0]["group"] == "indices"
    assert not (tmp_path / "data" / "live_watchlist.json").exists()      # reads never write
    s.add(["DIA"])
    assert (tmp_path / "data" / "live_watchlist.json").exists()


def test_edits_persist_and_do_not_touch_the_seed(tmp_path):
    seed = _seed(tmp_path, ["SPY"])
    path = str(tmp_path / "w.json")
    s = WatchlistStore(path, seed_path=seed)
    assert s.add(["nvda", " tsla ", "SPY"]) == ["NVDA", "TSLA"]      # cleaned, dup ignored
    s.remove(["SPY"])
    again = WatchlistStore(path, seed_path=seed)                       # a fresh process
    assert again.tickers() == ["NVDA", "TSLA"]
    assert json.load(open(seed))["symbols"] == [{"ticker": "SPY", "group": "stocks"}]


def test_cap_is_all_or_nothing(tmp_path):
    s = WatchlistStore(str(tmp_path / "w.json"), cap=3)
    s.add(["A", "B"])
    with pytest.raises(WatchlistFull, match="capped at 3"):
        s.add(["C", "D"])
    assert s.tickers() == ["A", "B"]                                   # nothing partially added
    s.add(["C"])
    assert s.tickers() == ["A", "B", "C"]


def test_empty_when_no_files(tmp_path):
    s = WatchlistStore(str(tmp_path / "w.json"), seed_path=str(tmp_path / "missing.json"))
    assert s.tickers() == []


def test_tracked_seed_is_the_users_46_names():
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    raw = json.load(open(os.path.join(root, "config", "live_watchlist.json")))
    tickers = [s["ticker"] for s in raw["symbols"]]
    assert len(tickers) == 46 == len(set(tickers))
    assert {"SPY", "ANT", "SPCX", "BTI", "MAGS", "MTUM"} <= set(tickers)

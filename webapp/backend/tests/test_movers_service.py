"""MoversService reads the day's polls and takes the previous close from the bar store."""
import datetime as dt
from zoneinfo import ZoneInfo

import pandas as pd

from barstore.intraday import live_tmp
from movers_service import MoversService

ET = ZoneInfo("America/New_York")


def test_previous_close_comes_from_stored_bars_not_the_vendor(tmp_path):
    d = tmp_path
    (d / "market_map").mkdir()
    pd.DataFrame({"ticker": ["AAA", "BBB"], "name": ["A", "B"], "sector": ["Tech", "Energy"],
                  "weight": [0.6, 0.4], "snapshot_date": ["2026-12-13"] * 2}
                 ).to_parquet(d / "market_map" / "spy_holdings.parquet")
    pd.DataFrame({"ticker": ["AAA", "AAA", "BBB", "BBB"],
                  "date": ["2026-12-16", "2026-12-17", "2026-12-16", "2026-12-17"],
                  "close": [100.0, 110.0, 50.0, 49.0], "volume": [1000.0, 9e9, 1000.0, 9e9]}
                 ).to_parquet(d / "bars.parquet")
    now = dt.datetime(2026, 12, 17, 16, 30, tzinfo=ET)
    ts = dt.datetime(2026, 12, 17, 16, 0, tzinfo=ET).timestamp()
    # after the close the vendor's previousClose has rolled to today's close
    q = pd.DataFrame({"ticker": ["AAA", "BBB"], "ts": [ts, ts], "open": [0, 0], "high": [0, 0],
                      "low": [0, 0], "close": [110.0, 49.0], "prev_close": [109.9, 49.1],
                      "volume": [1000.0, 500.0], "polled_at": [1.0, 1.0]})
    live_tmp.write_part(live_tmp.polls_dir(str(d), "2026-12-17"), q)
    m = MoversService(str(d)).movers(now=now)
    assert m["top_up"][0]["ticker"] == "AAA" and abs(m["top_up"][0]["ret"] - 0.10) < 1e-9
    assert abs(m["top_down"][0]["ret"] - (-0.02)) < 1e-9
    assert abs(m["index_move"] - (0.6 * 0.10 + 0.4 * -0.02)) < 1e-9
    # 16:00 ET = full session: rvol is volume over the average of sessions BEFORE today
    assert abs(m["top_up"][0]["rvol"] - 1.0) < 1e-9

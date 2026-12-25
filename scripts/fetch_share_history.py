"""Quarterly share counts and home category for every stock that could reach the RK pool.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/fetch_share_history.py

10 API calls per ticker (vendor fundamentals), ~2,350 tickers. Writes data/rk/share_history.parquet
(ticker, quarter_end, shares — on today's split basis) and data/rk/homes.parquet (ticker, home,
country). Resumable: tickers already in homes.parquet are skipped.
"""
import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pandas as pd                                 # noqa: E402

from barstore.adapters.eodhd import EODHDAdapter     # noqa: E402

log = logging.getLogger("fetch_share_history")
MIN_DOLLAR_VOLUME = 20e6            # the pool's own floor, on a year's median day
RESERVE = 40_000                    # calls left for the scheduled jobs


def candidates(data_dir: str) -> list[str]:
    s = pd.read_parquet(os.path.join(data_dir, "securities.parquet"))
    b = pd.read_parquet(os.path.join(data_dir, "bars.parquet"), columns=["ticker", "date", "close", "volume"],
                        filters=[("date", ">=", "2006-01-01")])
    dv = (b["close"] * b["volume"]).groupby([b["ticker"], b["date"].str[:4]]).median().groupby("ticker").max()
    return sorted(set(dv[dv >= MIN_DOLLAR_VOLUME].index) & set(s.loc[s["type"] == "common", "ticker"]))


def fetch(adapter, ticker: str):
    for wait in (0, 2, 8):
        time.sleep(wait)
        try:
            d = adapter._json(f"fundamentals/{ticker}.US", filter="General,outstandingShares") or {}
            break
        except Exception as e:                       # noqa: BLE001 — retried, then reported
            err = type(e).__name__
    else:
        return ticker, None, err
    def table(x):                                    # the vendor writes "NA" for a missing section
        return x if isinstance(x, dict) else {}
    d = table(d)
    g, q = table(d.get("General")), table(table(d.get("outstandingShares")).get("quarterly")).values()
    rows = [(ticker, x["dateFormatted"], float(x["shares"])) for x in q if x.get("shares")]
    return ticker, rows, (ticker, g.get("HomeCategory") or "", table(g.get("AddressData")).get("Country") or "")


def main() -> int:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    data_dir = os.environ["BARSTORE_DATA_DIR"]
    adapter = EODHDAdapter(os.environ["EODHD_API_TOKEN"])
    folder = os.path.join(data_dir, "rk")
    os.makedirs(folder, exist_ok=True)
    fs, fh = os.path.join(folder, "share_history.parquet"), os.path.join(folder, "homes.parquet")
    shares = pd.read_parquet(fs) if os.path.exists(fs) else pd.DataFrame(columns=["ticker", "quarter_end", "shares"])
    homes = pd.read_parquet(fh) if os.path.exists(fh) else pd.DataFrame(columns=["ticker", "home", "country"])
    todo = [t for t in candidates(data_dir) if t not in set(homes["ticker"])]
    used, limit = adapter.api_usage()
    room = max(0, (limit - used - RESERVE) // 10)
    log.info("%d to fetch, room for %d (%d of %d calls used)", len(todo), room, used, limit)
    failed = []
    for i in range(0, min(len(todo), room), 200):
        with ThreadPoolExecutor(4) as ex:
            out = list(ex.map(lambda t: fetch(adapter, t), todo[i:min(i + 200, room)]))
        failed += [(t, h) for t, r, h in out if r is None]
        good = [(r, h) for _, r, h in out if r is not None]
        shares = pd.concat([shares, pd.DataFrame([x for r, _ in good for x in r], columns=shares.columns)])
        homes = pd.concat([homes, pd.DataFrame([h for _, h in good], columns=homes.columns)])
        shares.to_parquet(fs, index=False)
        homes.to_parquet(fh, index=False)
        log.info("%d done, %d failed", len(homes), len(failed))
    log.info("finished: %d tickers, %d share rows, failed %s", len(homes), len(shares), failed[:10])
    return 0


if __name__ == "__main__":
    sys.exit(main())

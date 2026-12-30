# scripts/fetch_fundamentals.py
"""Company facts and every reported quarter for the stocks the screens cover: data/fundamentals/{facts,quarters}.parquet.

10 API calls a stock. Oldest first, skipping anything fetched in the last --days, and stopping before the account's daily
allowance falls under --reserve, so it can be run again to carry on. A stock that fails keeps its old rows.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/fetch_fundamentals.py [--days 5] [--reserve 8000]
"""
from __future__ import annotations

import argparse
import datetime as dt
import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from barstore import screens, statements                          # noqa: E402
from barstore.adapters.eodhd import EODHDAdapter                  # noqa: E402

log = logging.getLogger("fundamentals")
COST, BATCH, PACE = 10, 200, 15.0             # the vendor allows about 1,000 requests a minute


def write(path: str, x: pd.DataFrame) -> None:
    x.to_parquet(path + ".tmp", index=False)
    os.replace(path + ".tmp", path)


def merge(path: str, new: pd.DataFrame) -> pd.DataFrame:
    if os.path.exists(path):
        old = pd.read_parquet(path)
        new = pd.concat([old[~old["ticker"].isin(set(new["ticker"]))], new.astype({c: "float64" for c in new if new[c].isna().all()})], ignore_index=True)
    write(path, new)
    return new


def listed(data_dir: str) -> list[str]:
    """Every common stock that still trades, biggest traders first."""
    s = pd.read_parquet(os.path.join(data_dir, "securities.parquet"), columns=["ticker", "type"])
    b = pd.read_parquet(os.path.join(data_dir, "bars.parquet"), columns=["ticker", "date", "close", "volume"], filters=[("date", ">=", screens._back(data_dir, 30))])
    b = b[b["ticker"].isin(set(s[s["type"] == "common"]["ticker"]))]
    return list((b["close"] * b["volume"]).groupby(b["ticker"]).mean().sort_values(ascending=False).index)


def run(data_dir: str, adapter, days: int = 5, reserve: int = 8000, today: dt.date | None = None, sleep=time.sleep, names: list[str] | None = None, everyone: bool = False) -> int:
    today = today or dt.date.today()
    folder = os.path.join(data_dir, "fundamentals")
    os.makedirs(folder, exist_ok=True)
    fpath, qpath = os.path.join(folder, "facts.parquet"), os.path.join(folder, "quarters.parquet")
    want = names or screens.universe(data_dir)
    if everyone:                                     # the rest of the listed companies after them, as far as the allowance goes
        first = set(want)
        want = [*want, *(t for t in listed(data_dir) if t not in first)]
    when = pd.read_parquet(fpath, columns=["ticker", "fetched"]).set_index("ticker")["fetched"].to_dict() if os.path.exists(fpath) else {}
    fresh = (today - dt.timedelta(days=days)).isoformat()
    todo = sorted((t for t in want if when.get(t, "") < fresh), key=lambda t: (t not in first, when.get(t, "")) if everyone else when.get(t, ""))
    used, limit = adapter.api_usage()
    room = max(0, (limit - used - reserve) // COST)
    log.info("%d stocks, %d due, room for %d (%d of %d calls used)", len(want), len(todo), room, used, limit)
    done, failed = 0, []

    def one(t):
        try:
            return t, adapter._json(f"fundamentals/{t}.US")
        except Exception as e:                       # noqa: BLE001 — the old rows stay
            log.warning("%s: %s", t, type(e).__name__)
            return t, None
    todo = todo[:room]
    for i in range(0, len(todo), BATCH):
        t0 = time.monotonic()
        with ThreadPoolExecutor(6) as ex:
            got = list(ex.map(one, todo[i:i + BATCH]))
        good = [(t, j) for t, j in got if isinstance(j, dict) and j.get("General")]
        failed += [t for t, j in got if not (isinstance(j, dict) and j.get("General"))]
        if good:
            q = [r for t, j in good for r in statements.quarters(t, j)]
            if q:
                merge(qpath, pd.DataFrame(q))
            merge(fpath, pd.DataFrame([statements.facts(t, j, today.isoformat()) for t, j in good]))
            done += len(good)
        log.info("%d of %d", min(i + BATCH, len(todo)), len(todo))
        if failed and not good:
            log.error("a whole batch failed, stopping")
            break
        if i + BATCH < len(todo):
            sleep(max(0.0, PACE - (time.monotonic() - t0)))
    log.info("done: %d updated, %d failed %s", done, len(failed), failed[:10])
    return done


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=5)
    ap.add_argument("--reserve", type=int, default=8000)
    ap.add_argument("--names", help="a text file of tickers to fetch instead of the stocks the screens cover")
    ap.add_argument("--everyone", action="store_true", help="after those stocks, every other listed company")
    a = ap.parse_args()
    names = open(a.names).read().split() if a.names else None
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(root, "data")), EODHDAdapter(os.environ["EODHD_API_TOKEN"]), a.days, a.reserve, names=names, everyone=a.everyone)
    return 0


if __name__ == "__main__":
    sys.exit(main())

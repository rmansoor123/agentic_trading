"""Daily prices of US common stocks that no longer trade, so tests can include the companies that failed or were bought.
Writes only data/delisted/: list.parquet and parts/*.parquet (prices as traded, plus the vendor's adjusted close). Resumes where it stopped. One call a stock.
  .venv/bin/python scripts/fetch_delisted.py --max-calls 18000"""
from __future__ import annotations

import argparse
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

BASE, HOME = "https://eodhd.com/api", ("NYSE", "NASDAQ", "NYSE MKT", "AMEX", "NYSE ARCA", "BATS")
A_MINUTE, CHUNK, KEEP_FREE = 800, 400, 75_000            # calls a minute; stocks a file; calls of the day left for the live jobs


class Pace:
    def __init__(self, a_minute: int):
        self.gap, self.next, self.lock = 60 / a_minute, 0.0, threading.Lock()

    def wait(self):
        with self.lock:
            now = time.monotonic()
            at = max(now, self.next)
            self.next = at + self.gap
        time.sleep(max(0.0, at - now))


def get(path: str, key: str, **p):
    """JSON, or None for a stock the vendor does not hold. Errors never carry the address, because it holds the key."""
    for turn in range(4):
        try:
            r = requests.get(f"{BASE}/{path}", params={**p, "api_token": key, "fmt": "json"}, timeout=60)
        except requests.RequestException as e:
            why = type(e).__name__
        else:
            if r.status_code == 404:
                return None
            if r.ok:
                return r.json()
            why = f"status {r.status_code}"
            if r.status_code in (401, 402, 403):
                break
        time.sleep(2 ** turn)
    raise RuntimeError(f"{path}: {why}")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--data-dir", default="data")
    a.add_argument("--max-calls", type=int, default=18_000)
    a = a.parse_args()
    key, out = os.environ["EODHD_API_TOKEN"], Path(a.data_dir) / "delisted"
    (out / "parts").mkdir(parents=True, exist_ok=True)
    x = pd.DataFrame(get("exchange-symbol-list/US", key, delisted=1))
    x = x[(x["Type"] == "Common Stock") & x["Exchange"].isin(HOME)].drop_duplicates("Code")
    x.rename(columns=str.lower)[["code", "name", "exchange", "isin"]].to_parquet(out / "list.parquet", index=False)
    done = set()
    for f in (out / "parts").glob("*.parquet"):
        done |= set(pd.read_parquet(f, columns=["asked"])["asked"])
    todo = [c for c in x["Code"] if c not in done][: a.max_calls]
    print(f"{len(x)} stocks listed, {len(done)} stored, {len(todo)} to fetch now", flush=True)
    pace, bad = Pace(A_MINUTE), []

    def one(code):
        pace.wait()
        try:
            return code, get(f"eod/{code}.US", key, **{"from": "1990-01-01"})
        except RuntimeError as e:
            bad.append(str(e))
            return code, "failed"

    with ThreadPoolExecutor(12) as pool:
        for k in range(0, len(todo), CHUNK):
            used = get("user", key)
            if used["dailyRateLimit"] - used["apiRequests"] < KEEP_FREE:
                print("stopped: the rest of today's calls belong to the live jobs", flush=True)
                break
            rows = []
            for code, got in pool.map(one, todo[k: k + CHUNK]):
                if isinstance(got, str):
                    continue
                d = pd.DataFrame(got or [{"date": None}]).reindex(columns=["date", "open", "high", "low", "close", "adjusted_close", "volume"])
                d[d.columns[1:]] = d[d.columns[1:]].astype("float64")
                rows.append(d.assign(asked=code))
            if rows:
                f = out / "parts" / f"{int(time.time() * 1000)}.parquet"
                pd.concat(rows).to_parquet(f.with_suffix(".tmp"), index=False)
                f.with_suffix(".tmp").rename(f)
            print(f"{min(k + CHUNK, len(todo))} of {len(todo)}, {len(bad)} failed", flush=True)
            if len(bad) > 200:
                raise SystemExit(f"too many failures, first: {bad[0]}")
    print("finished", bad[:3], flush=True)


if __name__ == "__main__":
    main()

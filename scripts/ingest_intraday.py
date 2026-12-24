"""Ingest 1-minute intraday history for the intraday-eligible universe.

Writes one parquet per ticker to data/intraday_1m/, then derives the reference frame
(volume-by-time curve, intraday ATR, opening-range statistics) to
data/intraday_profile.parquet.

There is no bulk intraday endpoint — probed 2026-08-27: eod-bulk-last-day ignores
`interval` and returns EOD, intraday-bulk-last-day is 404, and multi-symbol `s=` on the
intraday endpoint returns one symbol. So this is one request per ticker, checkpointed so
a long run can be resumed rather than restarted.

Scope is the INTRADAY-eligible universe, not the daily one. The daily gate is $5M/day,
which is far too loose to scalp; the live watchlist floor is around $2.9B/day. Ingesting
down to the daily gate would compute ~1,600 curves that are never used AND miscalibrate
thresholds, since values fitted on $50M/day names do not transfer to $3B/day names.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/ingest_intraday.py [min_dollar_volume] [days]
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pandas as pd                                          # noqa: E402
import requests                                              # noqa: E402

from barstore.redact import hide_tokens                        # noqa: E402
from barstore.intraday.profile import session_profile        # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_BASE = "https://eodhd.com/api/intraday"
_CALLS_PER_REQUEST = 5          # measured 2026-08-24; EODHD weights intraday above EOD
_COLUMNS = ["datetime", "open", "high", "low", "close", "volume"]


def _fetch(session, ticker: str, token: str, start: int, end: int,
           retries: int = 3) -> pd.DataFrame | None:
    """One ticker's 1-minute bars. None on persistent failure — never raises.

    A single bad symbol must not abort a 300-ticker run.
    """
    url = f"{_BASE}/{ticker}.US"
    params = {"interval": "1m", "from": start, "to": end,
              "api_token": token, "fmt": "json"}
    for attempt in range(1, retries + 1):
        try:
            with hide_tokens():
                r = session.get(url, params=params, timeout=90)
            if r.status_code != 200:
                if r.status_code in (402, 403, 429):        # quota / auth — stop trying
                    print(f"  {ticker}: HTTP {r.status_code} — aborting retries")
                    return None
                raise RuntimeError(f"HTTP {r.status_code}")
            rows = r.json()
            if not rows:
                return None
            df = pd.DataFrame(rows)
            missing = [c for c in _COLUMNS if c not in df.columns]
            if missing:
                print(f"  {ticker}: missing columns {missing}")
                return None
            return df[_COLUMNS]
        except Exception as e:                               # noqa: BLE001
            if attempt == retries:
                print(f"  {ticker}: failed after {retries} attempts — {e}")
                return None
            time.sleep(1.5 * attempt)
    return None


def main() -> int:
    min_dv = float(sys.argv[1]) if len(sys.argv) > 1 else 250e6
    days = int(sys.argv[2]) if len(sys.argv) > 2 else 90
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    token = os.environ.get("EODHD_API_TOKEN")
    if not token:
        print("ERROR: EODHD_API_TOKEN not set")
        return 1

    out_dir = os.path.join(data_dir, "intraday_1m")
    os.makedirs(out_dir, exist_ok=True)
    ckpt_path = os.path.join(out_dir, "_checkpoint.json")
    done = set(json.load(open(ckpt_path)).get("done", [])) if os.path.exists(ckpt_path) else set()

    metrics = pd.read_parquet(os.path.join(data_dir, "metrics.parquet"))
    eligible = metrics[metrics["dollar_volume"].fillna(0) >= min_dv]
    tickers = sorted(eligible["ticker"])
    todo = [t for t in tickers if t not in done]

    print(f"intraday-eligible universe: {len(tickers)} names at >= ${min_dv/1e6:.0f}M/day")
    print(f"already ingested: {len(done)} | to fetch: {len(todo)}")
    print(f"estimated API cost: {len(todo) * _CALLS_PER_REQUEST:,} calls "
          f"({len(todo) * _CALLS_PER_REQUEST / 1000:.1f}k of a 100k/day limit)")
    if not todo:
        print("nothing to fetch")
    end = int(time.time())
    start = end - days * 86400

    t0 = time.time()
    session = requests.Session()
    ok = fail = 0
    for i, ticker in enumerate(todo, 1):
        df = _fetch(session, ticker, token, start, end)
        if df is None or df.empty:
            fail += 1
        else:
            df.to_parquet(os.path.join(out_dir, f"{ticker}.parquet"), index=False)
            ok += 1
            done.add(ticker)
        if i % 25 == 0 or i == len(todo):
            json.dump({"done": sorted(done), "min_dollar_volume": min_dv, "days": days},
                      open(ckpt_path, "w"))
            rate = i / max(time.time() - t0, 1e-9)
            print(f"  {i}/{len(todo)}  ok={ok} fail={fail}  "
                  f"{rate * 60:.0f}/min  eta {int((len(todo) - i) / max(rate, 1e-9) / 60)}m")
    json.dump({"done": sorted(done), "min_dollar_volume": min_dv, "days": days},
              open(ckpt_path, "w"))
    print(f"fetched {ok}, failed {fail} in {(time.time() - t0)/60:.1f}m")

    # ---- derive the reference frame -------------------------------------
    print("\nderiving intraday profiles...")
    rows = []
    files = [f for f in os.listdir(out_dir) if f.endswith(".parquet")]
    for j, fn in enumerate(sorted(files), 1):
        ticker = fn[:-len(".parquet")]
        try:
            bars = pd.read_parquet(os.path.join(out_dir, fn))
            prof = session_profile(bars)
        except Exception:                                    # noqa: BLE001
            prof = None
        if prof is None:
            continue
        orr = prof["opening_range"] or {}
        rows.append({
            "ticker": ticker,
            "volume_curve": json.dumps(prof["volume_curve"]),
            "intraday_atr_pct": prof["intraday_atr_pct"],
            "or_days": orr.get("days"),
            "or_breakout_rate": orr.get("breakout_rate"),
            "or_hold_rate": orr.get("hold_rate"),
            "or_avg_width_pct": orr.get("avg_or_width_pct"),
        })
        if j % 100 == 0:
            print(f"  profiled {j}/{len(files)}...")

    prof_path = os.path.join(data_dir, "intraday_profile.parquet")
    pd.DataFrame(rows).to_parquet(prof_path, index=False)
    size_gb = sum(os.path.getsize(os.path.join(out_dir, f))
                  for f in os.listdir(out_dir) if f.endswith(".parquet")) / 1024**3
    print(f"wrote {len(rows)} profiles -> {prof_path}")
    print(f"raw 1-minute store: {size_gb:.1f} GB in {out_dir}")
    print(f"total {(time.time() - t0)/60:.1f}m")
    return 0


if __name__ == "__main__":
    sys.exit(main())

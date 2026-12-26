# scripts/precompute_watchlist.py
"""Write data/running.json: stocks already running, by theme, plus the latest headline about each of
them and each stock on the one list. 5 API calls a stock (about 40 stocks); without a token, or when
the vendor fails, headlines are left out and the list is still written.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_watchlist.py
"""
from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

from barstore import sessions, watchlist as W                    # noqa: E402
from barstore import news_store                                   # noqa: E402
from barstore.adapters.eodhd import EODHDAdapter                 # noqa: E402
from precompute_focus import _TAIL                               # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NEWS_DAYS, MAX_NEWS = 10, 80


def headlines(names: dict[str, str], as_of: str, adapter) -> dict[str, dict]:
    since = (pd.Timestamp(as_of) - pd.Timedelta(days=NEWS_DAYS)).strftime("%Y-%m-%d")

    def one(item):
        t, name = item
        try:
            return t, W.best_headline(adapter.fetch_news(t, since), t, name)
        except Exception as e:                       # noqa: BLE001 — a headline is optional
            print(f"no headline for {t}: {type(e).__name__}")
            return t, None
    with ThreadPoolExecutor(3) as ex:
        return {t: h for t, h in ex.map(one, list(names.items())[:MAX_NEWS]) if h}


def run(data_dir: str, adapter=None) -> dict:
    def read(name, **kw):
        return pd.read_parquet(os.path.join(data_dir, name), **kw)
    secs = read("securities.parquet").drop_duplicates("ticker").set_index("ticker")
    since = (pd.Timestamp.today() - pd.Timedelta(days=430)).strftime("%Y-%m-%d")
    b = read("bars.parquet", columns=["ticker", "date", "close", "volume"], filters=[("date", ">=", since)])
    cov = sessions.session_coverage(b)
    b = b[b["date"].isin(cov[cov >= sessions.MIN_COVERAGE].index) & b["ticker"].isin(secs.index[secs["type"] == "common"])]
    b["dv"] = b["close"] * b["volume"]
    raw, dv = (b.pivot(index="date", columns="ticker", values=k) for k in ("close", "dv"))
    actions = read("corporate_actions.parquet")
    found = W.running(W.split_adjusted(raw, actions[actions["type"] == "split"]), dv)
    as_of = str(raw.index[-1])
    book = read("playbook.parquet")
    shorts = set(book.loc[(book["side"] == "short") & (book["kind"] == "tested"), "ticker"])
    path = os.path.join(data_dir, "focus.json")
    listed = {}
    if os.path.exists(path):
        with open(path) as f:
            listed = {x["ticker"]: x["name"] for x in json.load(f)["leads"]}
    names = {t: _TAIL.sub("", secs["name"].get(t) or t).strip(" ,-") for t in found["ticker"]}
    news = headlines({**listed, **names}, as_of, adapter) if adapter else {}
    rows = [{**r, "name": names[r["ticker"]], "industry": secs["industry"].get(r["ticker"]) or None,
             "market_cap": float(secs["market_cap"].get(r["ticker"]) or 0) or None,
             "headline": news.get(r["ticker"]), "short_list": r["ticker"] in shorts} for r in found.to_dict("records")]
    out = {"as_of": as_of, "count": len(rows), "odds": W.ODDS, "themes": W.themes(rows),
           "list_headlines": {t: news[t] for t in listed if t in news}}
    dest = os.path.join(data_dir, "running.json")
    with open(dest + ".tmp", "w") as f:
        json.dump(out, f, allow_nan=False)
    os.replace(dest + ".tmp", dest)
    print(f"running {as_of}: {len(rows)} stocks, {len(news)} headlines; themes "
          f"{[(g['theme'], len(g['stocks'])) for g in out['themes']]}")
    return out


if __name__ == "__main__":
    token = os.environ.get("EODHD_API_TOKEN", "")
    data = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    adapter = EODHDAdapter(token) if token else None
    if adapter:
        adapter.news_sink = news_store.stock_sink(data)
    run(data, adapter)

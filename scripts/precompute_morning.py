# scripts/precompute_morning.py
"""What moves the market this morning -> data/morning.json: the macro view with pre-market prices,
the market's headlines since the last close, and the stocks moving before the open with their news.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_morning.py [--once] [--macro-only | --industries-only]

Runs next to the briefing (scripts/run_briefing.sh, weekdays 5:45 and 6:15 AM PT) and once each
evening on the closing prices: the macro view (--once --macro-only), then the industries and the
trending stocks once the night's indicators exist (--once --industries-only). Each section stands alone: one
that fails is retried every 5 minutes until the open, and never replaces a good one from the same
morning. EODHD calls: about 3,100 a run of 100,000 a day.
"""
from __future__ import annotations

import datetime as dt
import glob
import json
import logging
import os
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

from barstore import market_news as N, movers as M, news_store, news_trades as NT, trending as T   # noqa: E402
from barstore.adapters.eodhd import EODHDAdapter                  # noqa: E402
from barstore.briefing import ET, confirmed                       # noqa: E402
from barstore.lab.panel import load_adjusted_bars                 # noqa: E402
from barstore.lab import fast_bars                            # noqa: E402
from barstore.macro.etfs import ALL, ETFS                     # noqa: E402
from barstore.macro import board as K, cds as C, company_cds as CC, correlation as X, industry as I, relative as REL, series as S, view as V, world as G   # noqa: E402
from barstore.market_calendar import session_close                # noqa: E402
from barstore.store.barstore import BarStore                      # noqa: E402
from barstore.watchlist import _FILLER                            # noqa: E402
from precompute_focus import _TAIL                                # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("morning")
RETRY_SECONDS, OPEN = 300, dt.time(9, 30)
MIN_DAY_DOLLARS, MIN_PRICE = 20e6, 5.0        # stocks one can trade in size
MIN_GAP, MIN_EARLY_DOLLARS = 0.03, 250_000    # a real move, on real trading
BIG_COMPANY, BIG_GAP = 50e9, 0.015            # half the move is news in a giant
EACH_SIDE = 12
MIN_FEEDS = 6
INDEXES = {"N225.INDX": "Japan (Nikkei)", "HSI.INDX": "Hong Kong (Hang Seng)", "GDAXI.INDX": "Germany (DAX)",
           "STOXX50E.INDX": "Europe (Euro Stoxx 50)", "VIX.INDX": "VIX", "USDJPY.FOREX": "Dollar vs yen",
           "EURUSD.FOREX": "Euro vs dollar", "BTC-USD.CC": "Bitcoin"}
EARLY = {"SPY": "S&P 500", "QQQ": "Nasdaq 100", "IWM": "Small caps", "TLT": "Long Treasury bonds",
         "GLD": "Gold", "USO": "Oil", "UUP": "Dollar"}
SECTIONS = ("macro", "board", "company_cds", "fx", "countries", "industries", "news", "movers", "news_trades", "trending", "correlation")
EVENING = ("macro", "board", "company_cds", "fx", "countries")
AFTER_INDICATORS = ("industries", "trending", "correlation")
MAX_ARTICLES = 100
COUNTRY_NEWS_DAYS, CALENDAR_DAYS = 4, 7


def last_session(data_dir: str) -> str:
    b = pd.read_parquet(os.path.join(data_dir, "benchmark.parquet"), columns=["date"])
    return str(b["date"].astype(str).max())


def close_time(day: str) -> dt.datetime:
    d = dt.date.fromisoformat(day)
    return session_close(d) or dt.datetime.combine(d, dt.time(16), tzinfo=ET)


def universe(data_dir: str, last: str) -> pd.DataFrame:
    """Common stocks trading $20M+ a day, with their last close, name and size."""
    since = (dt.date.fromisoformat(last) - dt.timedelta(days=30)).isoformat()
    b = pd.read_parquet(os.path.join(data_dir, "bars.parquet"), columns=["ticker", "date", "close", "volume"],
                        filters=[("date", ">=", since)])
    s = pd.read_parquet(os.path.join(data_dir, "securities.parquet"), columns=["ticker", "name", "type", "sector", "industry", "market_cap"])
    s = s[s["type"] == "common"].drop_duplicates("ticker").set_index("ticker")
    dollars = (b["close"] * b["volume"]).groupby(b["ticker"]).median()
    u = b[b["date"].astype(str) == last].drop_duplicates("ticker", keep="last").set_index("ticker")[["close"]]
    u = u.join(s, how="inner")
    return u[(dollars.reindex(u.index) >= MIN_DAY_DOLLARS) & (u["close"] >= MIN_PRICE)]


def quotes(adapter, tickers: list[str]) -> pd.DataFrame:
    parts = [tickers[i:i + 250] for i in range(0, len(tickers), 250)]

    def one(p):
        try:
            return adapter.fetch_extended_quotes(p)
        except Exception as e:                       # noqa: BLE001 — the other parts still count
            log.warning("quotes failed: %s", type(e).__name__)
            return None
    with ThreadPoolExecutor(3) as ex:
        got = [q for q in ex.map(one, parts) if q is not None and len(q)]
    if not got:
        return pd.DataFrame(columns=["eth_price", "eth_time", "eth_volume"])
    return pd.concat(got).drop_duplicates("ticker").set_index("ticker")


def early_prices(q: pd.DataFrame, since: dt.datetime, close: pd.Series) -> pd.Series:
    """Trades made after the last close, at prices the bid and ask confirm."""
    ok = q["eth_price"].gt(0) & q["eth_time"].gt(since.timestamp()) & confirmed(q, close.reindex(q.index))
    return q.loc[ok, "eth_price"].astype("float64")


def fresh_series(data_dir: str) -> tuple[pd.DataFrame, list[str]]:
    """Stored macro series with today's published values over them (kept in memory: the evening
    run owns the file). Returns the series that could not be refreshed too."""
    stored = S.SeriesStore(data_dir).read()
    token, key = os.environ.get("EODHD_API_TOKEN"), os.environ.get("FRED_API_KEY")

    def one(sid):
        try:
            return S.fetch_series(S.SERIES[sid], token, fred_api_key=key, pause=1.0)
        except Exception as e:                       # noqa: BLE001 — the stored copy stands in
            log.warning("%s not refreshed: %s", sid, type(e).__name__)
            return None
    with ThreadPoolExecutor(4) as ex:
        got = dict(zip(V.SERIES_USED, ex.map(one, V.SERIES_USED)))
    new = {k: v for k, v in got.items() if v is not None and len(v)}
    out = pd.concat([stored[~stored["series"].isin(new)], *new.values()], ignore_index=True)
    return out, sorted(set(got) - set(new))


def macro_section(data_dir: str, adapter, today: str, last: str, early: pd.Series) -> dict:
    start = (dt.date.fromisoformat(last) - dt.timedelta(days=1000)).isoformat()
    bars = load_adjusted_bars(BarStore(data_dir), V.TICKERS, start, last)
    px = bars.pivot(index="date", columns="ticker", values="close")
    px.index = px.index.astype(str)
    px = px[px["SPY"].notna()]
    series, stale = fresh_series(data_dir)
    breadth = pd.read_parquet(os.path.join(data_dir, "macro", "breadth.parquet"), columns=["date", "pct_above_200"])
    breadth = pd.Series(breadth["pct_above_200"].to_numpy(), index=breadth["date"].astype(str))
    live = V.with_live(px, today, early)
    out = V.assess(live, series, breadth)
    out["pre_market"] = len(live) > len(px)
    out["at_close"] = V.assess(px, series, breadth)["score"] if out["pre_market"] else out["score"]
    out["not_refreshed"] = stale
    out["early"] = [{"name": n, "ticker": t, "change": float(early[t] / px[t].dropna().iloc[-1] - 1)}
                    for t, n in EARLY.items() if t in early.index and t in px]
    abroad = []
    for sym, name in INDEXES.items():
        try:
            q = adapter.fetch_index_quote(sym)
        except Exception as e:                       # noqa: BLE001
            log.warning("%s: %s", sym, type(e).__name__)
            q = None
        if q:
            at = dt.datetime.fromtimestamp(q["time"], ET)
            abroad.append({"name": name, "price": q["price"], "change": q["change"], "at": at.isoformat(timespec="minutes")})
    out["abroad"] = abroad
    return out


def board_section(data_dir: str, adapter, today: str, last: str, early: pd.Series, at: str) -> dict:
    """Every asset class over the same periods. Each value goes to data/macro/markets.parquet, and a
    source that does not answer is shown from there with its date."""
    start = (dt.date.fromisoformat(last) - dt.timedelta(days=800)).isoformat()
    key, raw = os.environ.get("FRED_API_KEY"), {}

    def one(a):
        try:
            if a in K.FRED:
                s = S.fetch_series(S.SERIES[a], None, fred_api_key=key, pause=1.0)
                s = s[s["date"] >= start]
            else:
                s = S.fetch_eodhd(a, adapter.api_token, start=start)
            return a, s.set_index("date")["value"]
        except Exception as e:                       # noqa: BLE001 — the stored copy stands in
            log.warning("%s: %s", a, type(e).__name__)
            return a, None
    with ThreadPoolExecutor(5) as ex:
        raw.update({a: s for a, s in ex.map(one, [*K.EOD, *K.FRED]) if s is not None and len(s)})
    if len(raw) < len(K.EOD) / 2:
        raise RuntimeError(f"only {len(raw)} markets answered")
    funds = load_adjusted_bars(BarStore(data_dir), K.FUNDS, start, last)
    raw.update({t: g.set_index("date")["close"] for t, g in funds.groupby("ticker")})
    us5 = raw.get("US5Y.GBOND")
    raw.update(C.five_year(C.update(data_dir, today), rate=float(us5.iloc[-1]) / 100 if us5 is not None else 0.045))
    own = {a: s for a, s in raw.items() if a not in K.FUNDS and not a.startswith(("CDX", "ITRAXX"))}   # those two have their own tables
    K.store(data_dir, own, at)
    stored = K.load(data_dir)
    return K.build({**{a: stored[a] for a in stored if a not in raw}, **raw}, today, early)


def company_cds_section(data_dir: str, today: str) -> dict:
    """Companies with a quoted CDS spread, the ones getting worse first, next to their stock."""
    q = C.update(data_dir, today, sessions=135, fetch=CC.fetch_day, name="company_cds", columns=CC.COLUMNS)
    if q.empty:
        raise RuntimeError("no company CDS trades")
    s = pd.read_parquet(os.path.join(data_dir, "securities.parquet"), columns=["ticker", "name", "type", "market_cap"])
    names = CC.tickers(sorted({CC.key(n) for n in q["name"]} - {""}), s)
    start = (dt.date.fromisoformat(today) - dt.timedelta(days=60)).isoformat()
    px = load_adjusted_bars(BarStore(data_dir), sorted(set(names.values())), start, today)
    return CC.companies(q, s, px.pivot(index="date", columns="ticker", values="close"))


def industries_section(data_dir: str, last: str, uni: pd.DataFrame, early: pd.Series, now: dt.datetime) -> dict:
    ind = pd.read_parquet(os.path.join(data_dir, "macro", "industries.parquet"),
                          columns=["level", "group", "date", "n", "breadth_50", "index_ew"],
                          filters=[("date", ">=", (dt.date.fromisoformat(last) - dt.timedelta(days=800)).isoformat())])
    cols = ["ret_1d", "ret_5d", "mom_21", "mom_63", "ma200"]
    m = pd.read_parquet(os.path.join(data_dir, "metrics.parquet"), columns=["ticker", "as_of", *cols]).drop_duplicates("ticker").set_index("ticker")
    if str(m["as_of"].max())[:10] != last:
        raise RuntimeError(f"stock indicators are from {str(m['as_of'].max())[:10]}, not {last}")
    stocks = uni[uni["industry"].fillna("").str.strip().ne("")].join(m[cols])
    px = load_adjusted_bars(BarStore(data_dir), sorted(I.FUNDS.values()), (dt.date.fromisoformat(last) - dt.timedelta(days=800)).isoformat(), last)
    out = I.assess(ind, stocks, px.pivot(index="date", columns="ticker", values="close"), early, last)
    feeds = [(s, f) for s, fs in I.FEEDS.items() for f in fs]
    with ThreadPoolExecutor(5) as ex:
        got = list(ex.map(N._get, [f for _, f in feeds]))
    arts = {s: [a for (k, _), g in zip(feeds, got) if k == s for a in g or []] for s in I.FEEDS}
    answered = sum(g is not None for g in got)
    out["news"], out["news_ok"] = I.news(arts, now), answered >= I.MIN_FEEDS
    return out


def fx_section(adapter, today: str) -> dict:
    """The main currency pairs: today, a week, a month, three months, and the 200-day average."""
    start = (dt.date.fromisoformat(today) - dt.timedelta(days=420)).isoformat()

    def one(pair):
        try:
            h = S.fetch_eodhd(f"{pair}.FOREX", adapter.api_token, start=start)
            q = adapter.fetch_index_quote(f"{pair}.FOREX")
            return G.pair_row(pair, h, q, today)
        except Exception as e:                       # noqa: BLE001 — the other pairs still count
            log.warning("%s: %s", pair, type(e).__name__)
            return None
    with ThreadPoolExecutor(4) as ex:
        rows = [r for r in ex.map(one, [p[0] for p in G.PAIRS]) if r]
    if len(rows) < len(G.PAIRS) / 2:
        raise RuntimeError(f"only {len(rows)} of {len(G.PAIRS)} currency pairs answered")
    return {"pairs": rows, "summary": G.fx_summary(rows)}


def countries_section(data_dir: str, adapter, now: dt.datetime, last: str, fetch=N.fetch) -> dict:
    """Each country's stocks, economic headlines and calendar."""
    articles, answered = fetch(feeds=G.FEEDS)
    if answered < G.MIN_FEEDS:
        raise RuntimeError(f"only {answered} of {len(G.FEEDS)} country feeds answered")
    utc = now.astimezone(dt.timezone.utc)
    news = G.country_news(articles, (utc - dt.timedelta(days=COUNTRY_NEWS_DAYS)).isoformat())
    a, z = ((utc.date() + dt.timedelta(days=d)).isoformat() for d in (-COUNTRY_NEWS_DAYS, CALENDAR_DAYS))
    start = (dt.date.fromisoformat(last) - dt.timedelta(days=420)).isoformat()
    funds = [c[2] for c in G.COUNTRIES if c[2]]
    px = load_adjusted_bars(BarStore(data_dir), funds, start, last).pivot(index="date", columns="ticker", values="close")

    def calendar(code):
        try:
            return G.country_events(adapter.fetch_economic_events(a, z, country=code), pd.Timestamp(utc))
        except Exception as e:                       # noqa: BLE001
            log.warning("calendar %s: %s", code, type(e).__name__)
            return None
    with ThreadPoolExecutor(4) as ex:
        cal = dict(zip([c[0] for c in G.COUNTRIES if c[2]], ex.map(calendar, [c[0] for c in G.COUNTRIES if c[2]])))
    rows = []
    for code, name, fund, pair, _ in G.COUNTRIES:
        x = px[fund].dropna() if fund in px else pd.Series(dtype="float64")
        stocks = {"fund": fund, "day": V._ret(x, 1), "week": V._ret(x, 5), "month": V._ret(x, V.MONTH), "quarter": V._ret(x, V.QUARTER),
                  "vs_200": float(x.iloc[-1] / x.tail(200).mean() - 1)} if len(x) >= 200 else None
        rows.append({"code": code, "name": name, "pair": pair, "stocks": stocks, "news": news[code], "calendar": cal.get(code)})
    return {"countries": rows, "feeds": answered, "of": len(G.FEEDS)}


def news_section(since: dt.datetime, fetch=N.fetch) -> dict:
    articles, answered = fetch()
    if answered < MIN_FEEDS:
        raise RuntimeError(f"only {answered} of {len(N.FEEDS)} news feeds answered")
    return {"stories": N.pick(articles, since.astimezone(dt.timezone.utc).isoformat()),
            "feeds": answered, "of": len(N.FEEDS)}


def movers_section(adapter, uni: pd.DataFrame, q: pd.DataFrame, early: pd.Series, since: dt.datetime) -> dict:
    if q.empty:
        raise RuntimeError("no pre-market quotes")
    d = uni.assign(price=early.reindex(uni.index), volume=q["eth_volume"].reindex(uni.index)).dropna(subset=["price"])
    d["gap"] = d["price"] / d["close"] - 1
    big = d["market_cap"].ge(BIG_COMPANY) & d["gap"].abs().ge(BIG_GAP)
    d = d[(d["gap"].abs().ge(MIN_GAP) | big) & (d["price"] * d["volume"]).ge(MIN_EARLY_DOLLARS)]
    d["giant"] = d["market_cap"].ge(BIG_COMPANY)
    utc = since.astimezone(dt.timezone.utc)

    def side(x):                                     # the giants first: they move the index too
        x = x.sort_values("gap", key=lambda s: -s.abs())
        keep = pd.concat([x[x["giant"]].head(EACH_SIDE // 2), x]).loc[lambda y: ~y.index.duplicated()].head(EACH_SIDE)
        return keep.sort_values("gap", key=lambda s: -s.abs())

    def one(item):
        t, r = item
        name = _TAIL.sub("", str(r["name"] or t)).strip(" ,-")
        row = {"ticker": t, "name": name, "sector": r["sector"] or None, "gap": float(r["gap"]), "price": float(r["price"]),
               "prev_close": float(r["close"]), "dollars": float(r["price"] * r["volume"]), "giant": bool(r["giant"])}
        try:
            arts = [a for a in adapter.fetch_news(t, utc.date().isoformat(), 40) if a["date"] >= utc.isoformat()[:19] and not _FILLER.search(a["title"])]
        except Exception as e:                       # noqa: BLE001 — the move is still worth showing
            log.warning("no news for %s: %s", t, type(e).__name__)
            return {**row, "label": "News feed unavailable", "headline": None}
        why, head = M.reason(arts, t, name)
        label = "Check the price: extreme move with no story" if M.unconfirmed(row["gap"], why) else M.LABELS[why]
        return {**row, "label": label, "headline": head}
    with ThreadPoolExecutor(3) as ex:
        up, down = (list(ex.map(one, side(x).iterrows())) for x in (d[d["gap"] > 0], d[d["gap"] < 0]))
    return {"up": up, "down": down, "scanned": int(len(uni)), "traded": int(early.index.isin(uni.index).sum())}


def news_trades_section(data_dir: str, adapter, uni: pd.DataFrame, q: pd.DataFrame, early: pd.Series, since: dt.datetime, now: dt.datetime) -> dict:
    """Up to three news trades a side for this open (barstore.news_trades), written down for scoring while the open is still ahead."""
    if q.empty or "SPY" not in early:
        raise RuntimeError("no pre-market quotes")
    last, today = since.date().isoformat(), now.date().isoformat()
    utc = since.astimezone(dt.timezone.utc).isoformat()[:19]
    store = BarStore(data_dir)
    price = early.reindex(uni.index).dropna()
    spy = early["SPY"] / float(store.benchmark(last, last, as_of=last)["close"].iloc[-1]) - 1
    gap = price / uni["close"].reindex(price.index) - 1
    dollars = price * q["eth_volume"].reindex(price.index).astype("float64")
    kept: dict[str, list] = {}
    asked, failed = 0, 0

    def news(t):
        nonlocal asked, failed
        if t not in kept:
            asked += 1
            try:
                kept[t] = adapter.fetch_news(t, utc[:10], 40)
            except Exception as e:                   # noqa: BLE001 — its text holds the API token
                failed += 1
                log.warning("no news for %s: %s", t, type(e).__name__)
                kept[t] = []
        return kept[t]

    def stock(t, side):
        h = store.history(t, (since.date() - dt.timedelta(days=60)).isoformat(), last, as_of=last).drop_duplicates("date").set_index("date")
        prev = h["close"].shift(1)
        day = float(pd.concat([h["high"] - h["low"], (h["high"] - prev).abs(), (h["low"] - prev).abs()], axis=1).max(axis=1).tail(14).mean())
        return {"ticker": t, "name": _TAIL.sub("", str(uni.at[t, "name"] or t)).strip(" ,-"), "prev_close": float(uni.at[t, "close"]), "price": float(price[t]), "gap": float(gap[t]),
                "stop_pct": -side * day / float(uni.at[t, "close"])}
    out = {}
    for key, side in (("buys", 1), ("shorts", -1)):
        cards, left = NT.choose(side, gap, spy, dollars, uni, news, utc)
        out[key] = [{**c, "stocks": [stock(t, side) for t in c["stocks"]]} for c in cards]
        out[f"{key}_left"] = left[:5]
    if asked and failed > asked / 2:
        raise RuntimeError("the stock news feed is not answering")
    if now.time() < OPEN and last < today:
        path = os.path.join(data_dir, "news_trades_log.parquet")
        old = pd.read_parquet(path) if os.path.exists(path) else pd.DataFrame(columns=NT.COLUMNS)
        new = [{"as_of": last, "side": side, "ticker": s["ticker"], "name": s["name"], "source": c["title"] if c["kind"] == "group" else c["label"], "stop": s["stop_pct"], "target": None,
                "recorded_at": now.astimezone(dt.timezone.utc).isoformat(timespec="seconds")} for key, side in (("buys", "buy"), ("shorts", "short")) for c in out[key] for s in c["stocks"]]
        old = old[old["as_of"] != last]              # the later run before the same open replaces the earlier one
        new = pd.DataFrame(new, columns=NT.COLUMNS).astype({"stop": float, "target": float})
        both = new if old.empty else old if new.empty else pd.concat([old, new], ignore_index=True)
        both.to_parquet(path + ".tmp", index=False)
        os.replace(path + ".tmp", path)
    return {**out, "market": float(spy)}


def trending_section(data_dir: str, adapter, last: str, uni: pd.DataFrame, early: pd.Series, industries: dict | None, cds: dict | None) -> dict:
    """Stocks with a large move since the close, in the last session or over a week, and the story behind each."""
    cols = {"ret_1d": "1D", "ret_5d": "5D", "mom_21": "1M", "mom_126": "6M", "ma200": "ma200"}
    m = pd.read_parquet(os.path.join(data_dir, "metrics.parquet"), columns=["ticker", "as_of", *cols]).drop_duplicates("ticker").set_index("ticker")
    if str(m["as_of"].max())[:10] != last:
        raise RuntimeError(f"stock indicators are from {str(m['as_of'].max())[:10]}, not {last}")
    b = pd.read_parquet(os.path.join(data_dir, "bars.parquet"), columns=["ticker", "date", "volume"],
                        filters=[("date", ">=", (dt.date.fromisoformat(last) - dt.timedelta(days=45)).isoformat())])
    b["date"] = b["date"].astype(str)
    days = pd.read_parquet(os.path.join(data_dir, "benchmark.parquet"), columns=["date"])["date"].astype(str).drop_duplicates().sort_values().tolist()[-6:]
    past = b[b["date"] < last].sort_values("date").groupby("ticker")["volume"].apply(lambda v: v.tail(20).median())
    s = uni.join(m[list(cols)].rename(columns=cols))
    s["now"] = early.reindex(s.index) / s["close"] - 1
    s["volume_x"] = b[b["date"] == last].drop_duplicates("ticker").set_index("ticker")["volume"].reindex(s.index) / past.reindex(s.index)
    eps = T.surprise(pd.read_parquet(os.path.join(data_dir, "earnings.parquet"), filters=[("report_date", ">=", days[0])]), days)

    def utc(day):
        return close_time(day).astimezone(dt.timezone.utc).isoformat()[:19]
    since = {"now": utc(last), "1D": utc(days[-2]), "5D": utc(days[0])}
    rank = {r["name"]: r.get("rank") for r in (industries or {}).get("industries", [])}
    credit = {r["ticker"]: {"spread": r["spread"], "month": r["month"], "worse": r["worse"]} for r in (cds or {}).get("rows", []) if r.get("ticker")}
    found = T.in_play(s)

    def num(x):
        return float(x) if pd.notna(x) else None

    def one(item):
        t, r = item
        name = _TAIL.sub("", str(r["name"] or t)).strip(" ,-")
        price = r["close"] if pd.isna(r["now"]) else r["close"] * (1 + r["now"])
        row = {"ticker": t, "name": name, "sector": r["sector"] or None, "industry": r["industry"] or None, "industry_rank": rank.get(r["industry"]),
               "market_cap": num(r["market_cap"]), "price": float(price), "side": int(r["side"]), "over": r["over"],
               "moves": {k: num(r[k]) for k in ("now", "1D", "5D", "1M", "6M")}, "volume_x": num(r["volume_x"]),
               "trend": T.trend(r["close"], num(r["ma200"]), num(r["6M"])), "cds": credit.get(t)}
        reported = {"1D": eps[(t, last)]} if (t, last) in eps else {}
        week = [eps[(t, d)] for d in days[1:] if (t, d) in eps]
        if week:
            reported["5D"] = week[-1]
        try:
            arts = adapter.fetch_news(t, since["5D"][:10], MAX_ARTICLES)
        except Exception as e:                       # noqa: BLE001 — the move is still worth showing
            log.warning("no news for %s: %s", t, type(e).__name__)
            return {**row, "news_ok": False, "grade": "none", "why": None, "label": "News feed unavailable", "headline": None, "eps": None, "check_price": False, "tested_short": False}
        got = T.story(arts, t, name, row["side"], row["over"], since, reported, r["sector"] == "Healthcare")
        full = str(r["name"] or "")                  # the study matched on the full name
        big = max((row["moves"][p] for p in row["over"]), key=abs)
        return {**row, "news_ok": True, **got, "check_price": M.unconfirmed(big, got["why"]),
                "tested_short": T.tested_short(row["moves"]["1D"], (t, last) in eps, arts, t, full, f"{days[-2]}T20:00", f"{last}T23:59:59")}
    with ThreadPoolExecutor(4) as ex:
        rows = list(ex.map(one, found.iterrows()))
    if rows and not any(r["news_ok"] for r in rows):
        raise RuntimeError("no stock news answered")
    groups = T.with_industry(rows)
    studies = sorted(glob.glob(os.path.join(data_dir, "lab", "runs", "*_trending_news.json")))
    return {"rows": rows, "groups": groups, "scanned": int(len(uni)), "evidence": T.evidence(_load(studies[-1])) if studies else []}


def etf_minutes(adapter, last: str) -> tuple[pd.DataFrame, list[str]]:
    """15-minute closes (UTC times x ETFs) of the last few weeks, and the funds that did not answer. 5 API calls each."""
    end = close_time(last) + dt.timedelta(hours=1)
    a, z = int((end - dt.timedelta(days=22)).timestamp()), int(end.timestamp())

    def one(t):
        try:
            x = adapter.fetch_intraday(t, a, z)
            return t, x.set_index(pd.to_datetime(x["datetime"], utc=True))["close"].astype("float64") if len(x) else None
        except Exception as e:                       # noqa: BLE001 — the daily periods still count
            log.warning("no 5-minute prices for %s: %s", t, type(e).__name__)
            return t, None
    names = list(dict.fromkeys([*X.INDEXES, *ALL]))
    with ThreadPoolExecutor(5) as ex:
        got = dict(ex.map(one, names))
    return X.quarter_hours({t: s for t, s in got.items() if s is not None}), [t for t in names if got[t] is None]


def implied_correlation(adapter, start: str = "2020-01-01") -> dict | None:
    """Cboe's 3-month implied correlation: what options say about the 50 largest S&P 500 stocks moving together."""
    try:
        s = S.fetch_eodhd("COR3M.INDX", adapter.api_token, start=start).set_index("date")["value"]
        return {"now": float(s.iloc[-1]), "date": str(s.index[-1]), "percentile": float((s <= s.iloc[-1]).mean()), "median": float(s.median()), "since": str(s.index[0])[:4]}
    except Exception as e:                           # noqa: BLE001 — optional
        log.warning("implied correlation: %s", type(e).__name__)
        return None


def correlation_section(data_dir: str, adapter, last: str) -> dict:
    start = (dt.date.fromisoformat(last) - dt.timedelta(days=2300)).isoformat()    # three years, each ranked in its own past three
    ind = pd.read_parquet(os.path.join(data_dir, "macro", "industries.parquet"), columns=["level", "group", "date", "n", "index_ew"], filters=[("date", ">=", start)])
    if str(ind["date"].astype(str).max()) != last:
        raise RuntimeError(f"industry indexes do not reach {last}")
    px = load_adjusted_bars(BarStore(data_dir), sorted(X.INDEXES), start, last).pivot(index="date", columns="ticker", values="close")
    s = pd.read_parquet(os.path.join(data_dir, "securities.parquet"), columns=["industry", "sector", "type"])
    s = s[(s["type"] == "common") & s["sector"].fillna("").ne("")]
    out = X.snapshot(ind, px, s.groupby("industry")["sector"].agg(lambda v: v.mode().iloc[0]).to_dict())
    days = list(px.index[px["SPY"].notna()])
    w = fast_bars.tables(data_dir, [*X.INDEXES, *ALL], days[0], last, days)
    w["close"] = w["close"].ffill(limit=2)           # a day the vendor missed must not blank a year
    minutes, missing = etf_minutes(adapter, last)
    out["etfs"] = X.timeline(w["close"], minutes, X.levels(ind))
    out["periods"], out["minutes_day"], out["minutes_missing"] = list(X.PERIODS), str(minutes.index[-1].date()) if len(minutes) else None, missing
    out["pairs"] = REL.stretched(w["close"][list(ETFS)], (w["raw_close"] * w["volume"])[list(ETFS)].tail(20).mean())
    out["implied"] = implied_correlation(adapter)
    studies = sorted(glob.glob(os.path.join(data_dir, "lab", "runs", "*_correlation_strategies.json")))
    out["tests"] = _load(studies[-1]).get("tests", {}) if studies else {}
    return out


def _load(path: str) -> dict:
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def run(data_dir: str, adapter, now: dt.datetime | None = None, only=SECTIONS) -> dict:
    """Build the sections in `only`; the others are kept from the stored file."""
    now = (now or dt.datetime.now(ET)).astimezone(ET)
    today, last = now.date().isoformat(), last_session(data_dir)
    since = close_time(last)
    path = os.path.join(data_dir, "morning.json")
    old = _load(path)
    live = now >= since and last < today
    uni = universe(data_dir, last) if {"movers", "news_trades", "industries", "trending"} & set(only) else pd.DataFrame()
    q = quotes(adapter, sorted({*uni.index, *V.TICKERS, *K.FUNDS, *I.FUNDS.values()})) if live and {"macro", "board", "movers", "news_trades", "industries", "trending"} & set(only) else pd.DataFrame(columns=["eth_price", "eth_time", "eth_volume"])
    early = early_prices(q, since, uni["close"] if len(uni) else pd.Series(dtype="float64"))
    at = now.isoformat(timespec="minutes")
    build = {"macro": lambda: macro_section(data_dir, adapter, today, last, early),
             "board": lambda: board_section(data_dir, adapter, today, last, early, at),
             "company_cds": lambda: company_cds_section(data_dir, today),
             "fx": lambda: fx_section(adapter, today), "countries": lambda: countries_section(data_dir, adapter, now, last),
             "industries": lambda: industries_section(data_dir, last, uni, early, now),
             "news": lambda: news_section(since), "movers": lambda: movers_section(adapter, uni, q, early, since),
             "news_trades": lambda: news_trades_section(data_dir, adapter, uni, q, early, since, now),
             "trending": lambda: trending_section(data_dir, adapter, last, uni, early, out.get("industries"), out.get("company_cds")),
             "correlation": lambda: correlation_section(data_dir, adapter, last)}
    out = {"today": today, "last_session": last}
    failed = []
    for k in SECTIONS:
        prev = old.get(k)
        if k not in only:
            out[k] = prev
            continue
        try:
            out[k] = {**build[k](), "today": today, "last_session": last, "generated_at": at}
        except Exception as e:                       # noqa: BLE001 — each section stands alone
            log.warning("%s failed: %s %s", k, type(e).__name__, e if isinstance(e, RuntimeError) else "")
            failed.append(k)
            out[k] = {**prev, "failed_at": at} if prev and prev.get("today") == today else prev if k in EVENING + AFTER_INDICATORS else None
    out["failed"] = failed
    with open(path + ".tmp", "w") as f:
        json.dump(out, f, allow_nan=False)
    os.replace(path + ".tmp", path)
    if now.time() < OPEN and "news" in only:     # what could be read before that open, kept for good
        os.makedirs(os.path.join(data_dir, "macro", "mornings"), exist_ok=True)
        shutil.copyfile(path, os.path.join(data_dir, "macro", "mornings", f"{today}.json"))
    log.info("morning %s: score %s, %d stories, %d movers%s", today, (out["macro"] or {}).get("score"),
             len((out["news"] or {}).get("stories", [])), sum(len((out["movers"] or {}).get(s, [])) for s in ("up", "down")),
             f", FAILED {failed}" if failed else "")
    return out


def run_until_ok(data_dir: str, adapter, clock=lambda: dt.datetime.now(ET), sleep=time.sleep) -> dict:
    only = SECTIONS
    while True:
        now = clock()
        out = run(data_dir, adapter, now, only)
        if not out["failed"] or now + dt.timedelta(seconds=RETRY_SECONDS) >= dt.datetime.combine(now.date(), OPEN, tzinfo=ET):
            return out
        only = tuple(out["failed"])
        sleep(RETRY_SECONDS)


def main(argv: list[str]) -> int:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    adapter = EODHDAdapter(os.environ["EODHD_API_TOKEN"])
    adapter.news_sink = news_store.stock_sink(data_dir)
    if "--once" in argv:
        out = run(data_dir, adapter, only=EVENING if "--macro-only" in argv else AFTER_INDICATORS if "--industries-only" in argv else SECTIONS)
    else:
        out = run_until_ok(data_dir, adapter)
    return 1 if out["failed"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

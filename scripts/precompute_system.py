# scripts/precompute_system.py
"""Write data/system.json for the Trading system page: the market, what is trending over 1 to 12 months, and today's leads with every check behind them.
Reads stored data only, no API calls. New trades of the rule-based strategies are written down once, before they trade, in data/system_log.parquet.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_system.py
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))
from barstore import plan as P, themes, trend           # noqa: E402
from barstore.book import live as book                            # noqa: E402
from barstore.lab import fast_bars                                # noqa: E402
from barstore.practice import in_time                             # noqa: E402
from barstore.store.barstore import BarStore                      # noqa: E402
from barstore.system import leads as L                            # noqa: E402
from barstore.system import regime                                # noqa: E402
from barstore.system.growth import growth                         # noqa: E402
from precompute_focus import _TAIL                                # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACK, MIN_GROUP, MIN_THEME, STEADY = 440, 8, 4, 63
MORE = {"Cybersecurity": "PANW CRWD FTNT ZS OKTA S CHKP RBRK QLYS TENB VRNS RPD NET SAIL GEN NTSK"}      # longer than the short list on Themes
WINDOWS = list(trend.WINDOWS)


def num(x, d: int = 4):
    return None if x is None or not np.isfinite(float(x)) else round(float(x), d)


def load(data_dir: str):
    secs = pd.read_parquet(os.path.join(data_dir, "securities.parquet"), columns=["ticker", "name", "type", "industry", "market_cap"]).drop_duplicates("ticker").set_index("ticker")
    lists = {t.name: list(t.stocks) for t in themes.THEMES} | {k: v.split() for k, v in MORE.items()}
    common = secs.index[secs["type"].eq("common")]
    b = pd.read_parquet(os.path.join(data_dir, "bars.parquet"), columns=["ticker", "date"], filters=[("ticker", "==", "SPY")])
    as_of = str(b["date"].astype(str).max())
    first = (pd.Timestamp(as_of) - pd.Timedelta(days=int(BACK * 1.5))).strftime("%Y-%m-%d")
    days = sorted(d for d in b["date"].astype(str) if d >= first)
    want = sorted({*common, *(t for v in lists.values() for t in v if t in secs.index)} | {"SPY"})
    w = fast_bars.tables(data_dir, want, days[0], as_of, days, true_dividends=True)
    return secs, lists, as_of, w


def run(data_dir: str, now: dt.datetime | None = None) -> dict:
    t0, now = time.time(), now or dt.datetime.now(dt.timezone.utc)
    secs, lists, as_of, w = load(data_dir)
    traded = w["close"].where(w["volume"] > 0)
    spy, price = traded["SPY"], w["raw_close"].iloc[-1]
    dollars = (w["raw_close"] * w["volume"]).rolling(20, min_periods=15).median().iloc[-1]
    ok = (price >= L.MIN_PRICE) & (dollars >= L.MIN_DOLLARS) & traded.iloc[-1].notna()
    cols = [t for t in traded.columns if t != "SPY" and ok[t]]
    c = traded[cols].ffill(limit=3)
    m = trend.measure(c, spy)
    G = pd.DataFrame({k: m[k]["grade"].iloc[-1] for k in WINDOWS})
    R = pd.DataFrame({k: c.iloc[-1] / c.iloc[-1 - n] - 1 for k, n in trend.WINDOWS.items()})
    far = trend.stretch(c, spy).iloc[-1]
    held = {t for t in cols if P.pinned(c[t].tail(12))}             # most likely being bought at an agreed price
    daily = c.pct_change(fill_method=None).tail(STEADY)
    steady = daily.gt(spy.pct_change(fill_method=None).tail(STEADY), axis=0).sum() / daily.notna().sum()
    stage = {t: trend.age(G.loc[t].to_dict(), far[t]) for t in cols}
    q = pd.read_parquet(os.path.join(data_dir, "fundamentals", "quarters.parquet"), columns=["ticker", "quarter", "filed", "revenue", "net_income", "operating_cash"])
    comp = growth(q[q["ticker"].isin(cols)], P.sessions_after(as_of, 1))
    state = comp["state"].reindex(cols).fillna("unknown")
    industry = secs["industry"].reindex(cols).fillna("")
    groups = [L.group_row(k, "industry", list(v), G, R) for k, v in industry.groupby(industry).groups.items() if k and len(v) >= MIN_GROUP]
    for k, v in lists.items():
        v = [t for t in v if t in G.index]
        if len(v) >= MIN_THEME:
            groups.append({**L.group_row(k, "theme", v, G, R), "members": v})
    by_industry = {g["name"]: g for g in groups if g["kind"] == "industry"}
    name = lambda t: _TAIL.sub("", str(secs["name"].get(t) or t)).strip(" ,-")
    path = os.path.join(data_dir, "earnings_upcoming.parquet")
    u = pd.read_parquet(path, columns=["ticker", "report_date"]).astype(str) if os.path.exists(path) else pd.DataFrame(columns=["ticker", "report_date"])
    reports = u[u["report_date"] > as_of].groupby("ticker")["report_date"].min().to_dict()
    average = float(spy.tail(200).mean())
    market_up = bool(spy.iloc[-1] > average)

    def base(t: str, side: str, exit_date: str | None) -> dict:
        cap = secs["market_cap"].get(t)
        return {"ticker": t, "name": name(t), "industry": industry[t] or None, "market_cap": num(cap, 0) if cap and cap > 0 else None, "side": side, "close": num(price[t], 2),
                "grades": {k: num(G.loc[t, k], 0) for k in WINDOWS}, "returns": {k: num(R.loc[t, k]) for k in WINDOWS}, "stage": list(stage[t]), "steady": num(steady[t], 2),
                "report_date": reports.get(t), "exit_date": exit_date, "chart": [round(float(v), 4) for v in c[t].dropna().tail(63)],
                "against": L.against(side, market_up, reports.get(t), exit_date, stage[t], by_industry.get(industry[t]), num(c[t].iloc[-1] / c[t].iloc[-11] - 1), bool(G.loc[t, "6M"] <= -2))}

    # 1. leader dips
    s = L.dip_state({k: m[k]["grade"].tail(3) for k in ("3M", "6M")}, state, c, pd.Series(True, index=cols))
    figures = comp.to_dict("index")
    raw_ratio = price[cols] / c.iloc[-1]                             # adjusted closes end at today's price; kept in case they do not
    dips = []
    for t in s.index[(s["fired"] | s["waiting"]) & ~s.index.isin(list(held))]:
        x, trigger = s.loc[t], float(s.loc[t, "beat"] * raw_ratio[t])
        checks = L.dip_checks(G.loc[t].to_dict(), figures.get(t), x["dip_before"], x["dip"], float(price[t]), trigger, bool(x["fired"]))
        dips.append({**base(t, "buy", P.sessions_after(as_of, L.HOLD)), "strategy": "dip", "state": "triggered" if x["fired"] else "waiting", "trigger": round(trigger, 2),
                     "quarter": str(figures[t]["quarter"])[:10], "filed": str(figures[t]["filed"])[:10], "checks": checks})
    dips.sort(key=lambda x: (x["state"] != "triggered", x["trigger"] / x["close"]))

    # 2. the leaders of the leading industries: bought at a month's end while the market is above its average, shown all month
    month_end = P.sessions_after(as_of, 1)[:7] != as_of[:7]
    lead = L.sector_leaders(R["6M"], industry)
    names = [t for t in lead.index[lead["leader"]].tolist() if t not in held]
    names.sort(key=lambda t: -lead.loc[t, ["industry_rank", "stock_rank"]].sum())
    go = month_end and market_up
    sector = [{**base(t, "buy", P.sessions_after(as_of, L.HOLD)), "strategy": "sector", "state": "triggered" if go else "waiting", "checks": L.leader_checks(lead.loc[t].to_dict(), month_end, market_up)} for t in names]

    # 3. jumps that nobody has explained: shorted at the next open
    jumps, jump_note, mp = [], None, os.path.join(data_dir, "movers.json")
    moves = json.load(open(mp)) if os.path.exists(mp) else {}
    if moves.get("as_of") == as_of:
        for x in moves["moves"]:
            if x["ticker"] in industry.index and x["ticker"] not in held and all(k["ok"] for k in L.jump_checks(x, float(dollars[x["ticker"]]))):
                one = {**base(x["ticker"], "short", P.sessions_after(as_of, L.HOLD)), "strategy": "jump", "state": "triggered", "checks": L.jump_checks(x, float(dollars[x["ticker"]]))}
                if lead.loc[x["ticker"], "leader"]:
                    one["against"].append("It is also one of the Sector leaders, which argue for rising prices.")
                jumps.append(one)
    else:
        jump_note = "The day's big moves have not been read yet, so these shorts are missing."

    # 4. the Daily Book's strongest picks each way
    passed_over: list[dict] = []
    book_leads, note, pp = [], None, os.path.join(data_dir, "book", "parts.parquet")
    parts = pd.read_parquet(pp) if os.path.exists(pp) else pd.DataFrame(columns=["as_of"])
    if len(parts) and str(parts["as_of"].iloc[0]) == as_of:
        j = pd.read_parquet(os.path.join(data_dir, "book", "journal.parquet"))
        j = j[(j["as_of"].astype(str) == as_of) & (j["universe"] == book.DEFAULT[0]) & (j["variant"] == book.DEFAULT[1]) & j["ticker"].isin(cols)]
        passed_over = [{"ticker": t, "name": name(t), "side": "buy" if sd == "long" else "short"} for t, sd in j[["ticker", "side"]].itertuples(index=False) if t in held]
        j = j[~j["ticker"].isin(held) & j["ticker"].map(industry).ne("")]            # no industry: a trust or fund, not a company
        for side, which in (("buy", "long"), ("short", "short")):
            for t, score in j[j["side"] == which].sort_values("score", ascending=which == "short")[["ticker", "score"]].head(L.BOOK_PICKS).itertuples(index=False):
                sig = L.book_signals(parts[parts["ticker"] == t], side)
                book_leads.append({**base(t, side, P.sessions_after(as_of, 5)), "exit_date": None, "strategy": "book", "state": "triggered", "score": round(50 + 100 * float(score)), "signals": sig})
    else:
        note = "The Daily Book has not been built for this day yet, so its picks are missing."
    tr = os.path.join(data_dir, "book", "track.parquet")
    track = pd.read_parquet(tr) if os.path.exists(tr) else pd.DataFrame(columns=["universe", "variant"])
    mine, when = track[(track["universe"] == book.DEFAULT[0]) & (track["variant"] == book.DEFAULT[1])], os.path.join(data_dir, "book", "recorded.parquet")
    sure = book.in_time(mine, pd.read_parquet(when) if os.path.exists(when) else None) if len(mine) else pd.Series(dtype=bool)
    live = book.summary(mine[sure]) | {"not_counted": int((~sure).sum())}

    # 5. write the new trades down before they trade, and score the earlier ones
    lp, trade_date = os.path.join(data_dir, "system_log.parquet"), P.sessions_after(as_of, 1)
    log = pd.read_parquet(lp) if os.path.exists(lp) else pd.DataFrame(columns=P.COLUMNS)
    source = {"dip": "Leader dip", "sector": "Sector leaders", "jump": "Jump fade"}
    written = set(log.loc[log["as_of"] == as_of, "source"])            # each strategy is written once a day and never changed
    new = [x for x in dips + sector + jumps if x["state"] == "triggered" and source[x["strategy"]] not in written]
    if new and in_time(as_of, now, trade_date):
        add = pd.DataFrame([{"as_of": as_of, "side": x["side"], "ticker": x["ticker"], "name": x["name"], "source": source[x["strategy"]], "stop": np.nan, "target": np.nan,
                             "recorded_at": now.isoformat(timespec="seconds")} for x in new], columns=P.COLUMNS)
        log = add if log.empty else pd.concat([log, add], ignore_index=True)
        log.to_parquet(lp + ".tmp", index=False)
        os.replace(lp + ".tmp", lp)
    trades = []
    if len(log):
        store, start = BarStore(data_dir), str(log["as_of"].min())
        bench = store.benchmark(start, as_of, as_of=as_of).drop_duplicates("date").set_index("date")
        bars = {t: store.history(t, start, as_of, as_of=as_of).drop_duplicates("date").set_index("date") for t in log["ticker"].unique()}
        trades = P.trades(log, bars, bench, {"buy": L.HOLD, "short": L.HOLD})

    macro = lambda n: pd.read_parquet(os.path.join(data_dir, "macro", n))
    bars = pd.DataFrame({k: w[k]["SPY"] for k in ("high", "low", "close")}).ffill()
    state_now = regime.states(bars, macro("series.parquet"), macro("breadth.parquet"), daily, groups, as_of)
    order = sorted(cols, key=lambda t: -G.loc[t].fillna(0).sum())
    stocks = [{"t": t, "n": name(t), "i": industry[t], "c": num((secs["market_cap"].get(t) or np.nan) / 1e9, 1), "g": [num(G.loc[t, k], 0) for k in WINDOWS], "r": [num(R.loc[t, k], 3) for k in WINDOWS],
               "s": list(stage[t]), "co": state[t], "p": t in held, "d": num(steady[t], 2)} for t in order]
    out = {"as_of": as_of, "trade_date": trade_date, "updated": now.isoformat(timespec="seconds"),
           "market": {"spy": num(price["SPY"], 2), "vs_200d": num(spy.iloc[-1] / average - 1), "up": market_up, "above": num((c.iloc[-1] > c.rolling(200).mean().iloc[-1]).sum() / c.rolling(200).mean().iloc[-1].notna().sum(), 3),
                      "stocks": len(cols), "counts": {k: {"up": int((G[k] == 3).sum()), "down": int((G[k] == -3).sum())} for k in WINDOWS}},
           "groups": sorted(groups, key=lambda g: -g["score"]), "stocks": stocks, "dips": dips, "book": book_leads, "book_note": note, "passed_over": passed_over, "book_live": live, "sector": sector, "jumps": jumps, "jump_note": jump_note, "month_end": month_end, "regime": state_now,
           "trades": trades, "summary": {k: P.summary([x for x in trades if x["source"] == v])["short" if k == "jump" else "buy"] for k, v in source.items()}}
    dest = os.path.join(data_dir, "system.json")
    with open(dest + ".tmp", "w") as f:
        json.dump(out, f, allow_nan=False)
    os.replace(dest + ".tmp", dest)
    print(f"trading system {as_of}: {len(cols)} stocks, {len(groups)} groups, dips {[x['ticker'] for x in dips if x['state'] == 'triggered']} + {sum(x['state'] == 'waiting' for x in dips)} waiting, jump shorts {[x['ticker'] for x in jumps]}, sector leaders {len(sector)}{'' if go else ' (watch)'}, "
          f"book {[x['ticker'] for x in book_leads]}, {time.time() - t0:.0f}s")
    return out


if __name__ == "__main__":
    run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")))

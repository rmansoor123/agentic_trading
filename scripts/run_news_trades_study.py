# scripts/run_news_trades_study.py
"""News trades study (docs/superpowers/specs/2026-12-30-news-trades-design.md). Headlines cost 5 API calls a stock and day, once;
they are kept in data/lab/group_headlines.parquet.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_news_trades_study.py [--events 0]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

import numpy as np                                                # noqa: E402
import pandas as pd                                               # noqa: E402

from barstore import news_trades as NT, sessions                  # noqa: E402
from barstore.adapters.eodhd import EODHDAdapter                  # noqa: E402
from barstore.briefing import ET                                  # noqa: E402
from barstore.lab import fast_bars                                # noqa: E402
from barstore.lab.panel import load_benchmark, market_regime      # noqa: E402
from barstore.lab.verdict import judge                            # noqa: E402
from barstore.store.barstore import BarStore                      # noqa: E402
from run_overreaction_study import fetch                          # noqa: E402

START, SEED, ASK = "2014-01-01", 7, 5
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def summarise(x: pd.Series, h: int, regime: pd.Series) -> dict:
    """`x`: one result a day."""
    x = x.dropna().sort_index()
    out = {"days": int(len(x)), "mean": float(x.mean()) if len(x) else None, "win": float((x > 0).mean()) if len(x) else None}
    if len(x) < 100:
        return {**out, "verdict": "too few"}
    v = judge(x, h, regime)
    out |= {"t": float(v.t), "periods": v.positive_periods, "early": float(x[x.index < "2021"].mean()) if (x.index < "2021").any() else None, "late": float(x[x.index >= "2021"].mean()),
            "raw_t": float(x.mean() / x.std() * np.sqrt(len(x)))}
    return {**out, "verdict": "pass" if v.passed else "no"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--events", type=int, default=0, help="group moves since 2021 to look up news for")
    ap.add_argument("--since", default=START)
    a, t0 = ap.parse_args(), time.time()
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    store = BarStore(data_dir)
    cov = pd.read_parquet(os.path.join(data_dir, "bars.parquet"), columns=["ticker", "date"], filters=[("date", ">=", f"{int(a.since[:4]) - 1}-10-01")])
    cov["date"] = cov["date"].astype(str)
    cov = sessions.session_coverage(cov)
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index)
    secs = store._read_table("securities").drop_duplicates("ticker").set_index("ticker")
    industry = secs.loc[secs["type"] == "common", "industry"]
    w = fast_bars.tables(data_dir, [*industry.index, "SPY"], days[0], days[-1], days, true_dividends=True)
    o, c = w["open"], w["close"]
    dollars = (w["raw_close"] * w["volume"]).rolling(20, min_periods=20).mean().shift(1)
    ok = (w["raw_close"].shift(1) >= NT_PRICE) & (dollars >= NT_DOLLARS) & (o > 0) & (w["volume"] > 0)
    gap = (o / c.shift(1) - 1)
    res = {1: c / o - 1, 5: c.shift(-4) / o - 1}
    over = {h: r.sub(r["SPY"], axis=0).clip(-0.5, 0.5) for h, r in res.items()}
    regime = market_regime(load_benchmark(store, days[0], days[-1], sessions=set(days)))
    print(f"prices ready ({time.time() - t0:.0f}s)", flush=True)

    rows, lone = [], []
    for d in (x for x in days if x >= a.since):
        m = ok.loc[d]
        names = m.index[m & (m.index != "SPY")]
        g, spy = gap.loc[d, names], gap.at[d, "SPY"]
        found = NT.in_play(g, spy, NT.groups(industry.reindex(names)))
        grouped = {s for f in found for s in f["stocks"]}
        for f in found:
            rows.append({"date": d, "group": f["group"], "side": f["side"], "middle": f["middle"], "stocks": f["stocks"],
                         "ask": dollars.loc[d, f["stocks"]].nlargest(ASK).index.tolist(), **{f"x{h}": f["side"] * over[h].loc[d, f["stocks"]].mean() for h in over}})
        x = (g - spy)[g.abs() <= NT.MAX_GAP]
        for side in (1, -1):
            s = [t for t in x.index[side * x >= NT.STOCK_GAP] if t not in grouped]
            if s:
                lone.append({"date": d, "side": side, **{f"x{h}": side * over[h].loc[d, s].mean() for h in over}})
    ev, lone = pd.DataFrame(rows), pd.DataFrame(lone)
    ev = ev[~ev.assign(k=ev["stocks"].map(lambda s: ",".join(sorted(s)))).duplicated(["date", "k"])]
    print(f"{len(ev):,} group moves on {ev['date'].nunique():,} days ({time.time() - t0:.0f}s)", flush=True)
    out = {"end": days[-1], "events": int(len(ev)), "tests": {}}

    def show(name, x):
        for side, word in ((1, "buy"), (-1, "short")):
            for h in over:
                r = out["tests"][f"{name}/{word}/{h}"] = summarise(x[x["side"] == side].groupby("date")[f"x{h}"].mean(), h, regime) | {"n": int((x["side"] == side).sum())}
                print(f"{name:12s} {word:5s} {h}d", {k: round(v, 4) if isinstance(v, float) else v for k, v in r.items()}, flush=True)
    show("all", ev)
    show("lone", lone)
    if a.events:
        late = ev[(ev["date"] >= "2021-01-01") & (ev["date"] <= days[-6])]
        s = pd.concat([g.sample(min(len(g), a.events // 2), random_state=SEED) for _, g in late.groupby("side")]).reset_index(drop=True)
        before = dict(zip(days[1:], days[:-1]))
        ask = s[["date", "ask"]].explode("ask").rename(columns={"ask": "ticker"}).drop_duplicates()
        print(f"news for {len(ask):,} stock days", flush=True)
        from barstore.market_calendar import session_close
        heads = fetch(ask, {}, before, EODHDAdapter(os.environ["EODHD_API_TOKEN"]), os.path.join(data_dir, "lab", "group_headlines.parquet"))
        have = {(t, d): [{"date": str(k[0]), "title": k[1]} for k in json.loads(x)] for t, d, x in zip(heads["ticker"], heads["date"], heads["titles"])}

        def utc(d, t):
            return dt.datetime.combine(dt.date.fromisoformat(d), t, ET).astimezone(dt.timezone.utc).isoformat()[:19]
        def shut(d):
            x = session_close(dt.date.fromisoformat(d))
            return x.astimezone(dt.timezone.utc).isoformat()[:19] if x else utc(d, dt.time(16))
        s["story"] = [(NT.story(g, {t: have.get((t, d), []) for t in ask_}, shut(before[d]), utc(d, dt.time(9, 30))) or {}).get("title") for g, d, ask_ in zip(s["group"], s["date"], s["ask"])]
        print(f"story for {s['story'].notna().mean():.0%} of {len(s):,}")
        show("story", s[s["story"].notna()])
        show("no_story", s[s["story"].isna()])
        s.drop(columns=["stocks", "ask"]).to_parquet(os.path.join(data_dir, "lab", "runs", f"{days[-1]}_news_trades_events.parquet"), index=False)
        with open(os.path.join(data_dir, "lab", "runs", f"{days[-1]}_news_trades.json"), "w") as f:
            json.dump(out, f, indent=1)
    print(f"done ({time.time() - t0:.0f}s)")
    return 0


NT_PRICE, NT_DOLLARS = 5.0, 20e6

if __name__ == "__main__":
    sys.exit(main())

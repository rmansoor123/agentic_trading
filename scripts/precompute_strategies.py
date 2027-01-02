# scripts/precompute_strategies.py
"""Every strategy with a baseline test: today's stocks each way, and its past trades in each. No API calls. The verdict on each rule is not made here: every page shows the one in
src/barstore/system/results.json, which also counts companies that no longer trade (docs/research/code/phase1_final.py).
Writes data/strategy_signals.json (rules, today's stocks; the untested hypotheses with their rule only) and data/strategy_trades.parquet (every past trade, sorted by stock).
Rules: src/barstore/system/detectors.py. Measuring: src/barstore/system/measure.py. Three processes, about a minute.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_strategies.py
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import sys
import time
import warnings

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

from barstore import plan as P                                      # noqa: E402
from barstore.system import detectors as X, measure as Y            # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEEP = ["n", "side", "ticker", "d", "entry", "exit", "days", "state", "r", "ex", "gross", "spy", "counted"]


def num(x, d: int = 4):
    return None if x is None or not np.isfinite(float(x)) else round(float(x), d) + 0.0


def next_month(as_of: str, entry: str) -> str:
    """The session a monthly list is renewed on: the first one of the month after the one it was bought in."""
    k = 1
    while (d := P.sessions_after(as_of, k))[:7] <= entry[:7]:
        k += 1
    return d


def latest_session(data_dir: str) -> str:
    return str(pd.read_parquet(os.path.join(data_dir, "bars.parquet"), columns=["ticker", "date"], filters=[("ticker", "==", "SPY")])["date"].astype(str).max())


def part(job: tuple[str, tuple[str, ...], str, str]) -> tuple[list[dict], pd.DataFrame, dict]:
    """One process: some of the rules, over the whole history."""
    data_dir, parts, start, first = job
    warnings.filterwarnings("ignore")
    as_of = latest_session(data_dir)
    D = X.Data(data_dir, start=start, next_day=P.sessions_after(as_of, 1))
    rules, kept, last = [], [], {}
    for s in X.signals(D, parts):
        c = s.world.c if s.world else D.c
        raw = pd.Series(1.0, c.columns) if s.world else (D.raw.iloc[-1] / D.c.iloc[-1])          # past prices carry dividends; levels are shown in today's dollars
        z = Y.traded(D, s, first)
        now = z[z.state.ne("closed") & z.ticker.map(c.iloc[-1].notna() & (raw.notna()))].drop_duplicates("ticker", keep="last")
        dollars = pd.Series(np.nan, c.columns) if s.world else (D.raw * D.sold).rolling(20, min_periods=15).median().iloc[-1]
        for t in now.ticker:
            last.setdefault(t, {"p": num(c[t].iloc[-1] * raw[t], 2), "dollars": num(dollars[t], 0), "held": bool(not s.world and P.pinned(c[t].tail(12)))})
        renew = s.hold == 21 and len(z) and z.how.isin(["renewed"]).any()
        out = lambda x: next_month(as_of, P.sessions_after(as_of, 1) if x.state == "new" else x.entry) if renew else P.sessions_after(as_of, s.hold - x.days + (x.state == "new"))
        rows = [{"t": x.ticker, "d": x.d, "entry": P.sessions_after(as_of, 1) if x.state == "new" else x.entry, "new": x.state == "new", "stop": num(x.stop * raw[x.ticker], 2), "target": num(x.target * raw[x.ticker], 2),
                 "out": out(x), "so_far": None if x.state == "new" else num(x.r)} for x in now.itertuples()]
        rules.append({"n": s.n, "side": "buy" if s.side > 0 else "short", "name": s.name, "rule": X.HOW[s.n][s.side < 0], "hold": s.hold, "now": rows})
        kept.append(z[KEEP])
    whole = []
    if "batch_price" in parts:
        macro = {}
        look = lambda k: macro.setdefault(k, D.macro(k))
        for m in X.market(D.spy, look):
            begin = max(first, str(look(m["since"]).first_valid_index()) if m["since"] else first)
            whole.append({"n": m["n"], "name": m["name"], "side": "for" if m["side"] > 0 else "against", "on": bool(m["on"].iloc[-1]), "record": Y.market_record(m["on"], m["side"], D.spy, begin)})
    return rules, pd.concat(kept), {"stocks": last, "market": whole, "as_of": as_of}


def run(data_dir: str, start: str = X.FROM, first: str = Y.FIRST, processes: int = 3) -> dict:
    t0 = time.time()
    jobs = [(data_dir, p, start, first) for p in X.SPLIT]
    if processes > 1:
        with mp.get_context("spawn").Pool(processes) as pool:
            done = pool.map(part, jobs, chunksize=1)
    else:
        done = [part(j) for j in jobs]
    if len({x["as_of"] for _, _, x in done}) != 1:
        raise RuntimeError("prices changed while this ran; run it again")
    stocks: dict = {}
    for _, _, x in done:
        stocks.update(x["stocks"])
    sec = pd.read_parquet(os.path.join(data_dir, "securities.parquet"), columns=["ticker", "name", "industry"]).drop_duplicates("ticker").set_index("ticker")
    from precompute_focus import _TAIL
    for t, x in stocks.items():
        x["name"] = _TAIL.sub("", str(sec["name"].get(t) or t)).strip(" ,-")
        i = sec["industry"].get(t)
        x["industry"] = i if isinstance(i, str) and i else None
    rules = sorted((r for a, _, _ in done for r in a), key=lambda r: (r["n"], r["side"]))
    for r in rules:                                                   # newest first, then the most traded
        r["now"].sort(key=lambda x: stocks[x["t"]]["dollars"] or 0, reverse=True)
        r["now"].sort(key=lambda x: x["d"], reverse=True)
    trades = pd.concat([z for _, z, _ in done]).sort_values(["ticker", "n", "side", "d"], ignore_index=True)
    trades[["r", "ex", "gross", "spy"]] = trades[["r", "ex", "gross", "spy"]].astype("float32")
    out = {"as_of": done[0][2]["as_of"], "first": first, "rules": rules, "hypotheses": [{"n": n, "side": side, "rule": X.HOW[n][k]} for n in X.NEW for k, side in enumerate(("buy", "short"))], "market": [m for _, _, x in done for m in x["market"]], "stocks": stocks}
    paths = [os.path.join(data_dir, n) for n in ("strategy_trades.parquet", "strategy_signals.json")]
    trades.to_parquet(paths[0] + ".tmp", index=False, row_group_size=20_000)
    with open(paths[1] + ".tmp", "w") as f:
        json.dump(out, f, allow_nan=False, separators=(",", ":"))
    for p in paths:                                                    # both are complete before either replaces the old one
        os.replace(p + ".tmp", p)
    print(f"strategies {out['as_of']}: {len({r['n'] for r in rules})} strategies, {len(rules)} sides, {sum(x['new'] for r in rules for x in r['now'])} new and {sum(not x['new'] for r in rules for x in r['now'])} open; {len(trades):,} trades; {time.time() - t0:.0f}s")
    return out


if __name__ == "__main__":
    run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")))

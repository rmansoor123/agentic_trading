"""Intraday strategy lab: test the seven pre-registered strategies on the watchlist's
1-minute research history (spec docs/superpowers/specs/2026-12-17-intraday-lab-design.md).

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_intraday_lab.py \
        [--strategies orb,gap,...] [--names SPY,QQQ,...]

No API calls. Writes data/intraday_lab/runs/<date>.md and <date>_trades.parquet.
"""
from __future__ import annotations

import argparse
import datetime as dt
import logging
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from barstore.intraday_lab import data, evaluate, report, strategies

log = logging.getLogger("intraday_lab")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_universe(data_dir: str, names: list[str]) -> dict:
    splits = data.load_splits(data_dir)
    U = {}
    for t in names:
        S = data.load(data_dir, t, splits)
        if S is None or len(S.days) == 0:
            log.warning("%s: no intraday history", t)
            continue
        U[t] = S
        log.info("%s: %d sessions", t, len(S.days))
    return U


def _gap_premarket_split(df: pd.DataFrame, U: dict, spy_up: dict, n_test: int) -> dict:
    """Test trades of the chosen gap combo split by pre-market volume vs that ticker's
    own median pre-market volume over its train sessions (known before 09:30)."""
    med = {}
    for t, S in U.items():
        m = np.array([d <= evaluate.TRAIN_END for d in S.days])
        med[t] = float(np.median(S.pm_vol[m])) if m.any() else float("nan")
    pm = []
    for r in df.itertuples():
        S = U[r.ticker]
        pm.append(S.pm_vol[S.index()[r.day]])
    df = df.assign(pm=pm, pm_med=[med[t] for t in df["ticker"]])
    hi = df[df["pm"] > df["pm_med"]]
    lo = df[df["pm"] <= df["pm_med"]]
    return {"pre-market volume above the stock's median": evaluate.stats(hi, n_test, spy_up),
            "pre-market volume at/below median": evaluate.stats(lo, n_test, spy_up)}


def run(data_dir: str, names: list[str] | None = None, only: list[str] | None = None,
        out_dir: str | None = None, run_date: str | None = None) -> dict:
    wl = data.watchlist(REPO)
    names = names or [s["ticker"] for s in wl]
    stocks = {s["ticker"] for s in wl if s["group"] == "stocks"}
    U = load_universe(data_dir, names)
    if "SPY" not in U:
        raise SystemExit("SPY history is required (market up/down days, session counts)")
    spy = U["SPY"]
    spy_up = {d: bool(c > p) for d, c, p in zip(spy.days, spy.close, spy.prev_close) if np.isfinite(p)}
    n_train = int(sum(d <= evaluate.TRAIN_END for d in spy.days))
    n_test = len(spy.days) - n_train
    base = evaluate.Baseline(U)

    results, frames = {}, []
    for name in only or list(strategies.GRIDS):
        grid = strategies.GRIDS[name]
        res = {"grid": grid, "train": [], "test": [], "frames": []}
        t0 = time.time()
        for i, params in enumerate(grid):
            df = evaluate.trades_frame(strategies.run(name, params, U, stocks))
            df = df[np.isfinite(df["ret"].astype(float))] if not df.empty else df
            if not df.empty:
                df = df.assign(period=evaluate.period_of(df["day"]).values)
                df = df.assign(baseline=base.per_trade(df))
            for period, n in (("train", n_train), ("test", n_test)):
                part = df[df["period"] == period] if not df.empty else df
                res[period].append(evaluate.stats(part, n, spy_up))
            res["frames"].append(df)
            if not df.empty:
                frames.append(df.assign(strategy=name, combo=i,
                                        params=report._params(params)))
        res["chosen"] = evaluate.select(res["train"])
        res["pass"] = res["chosen"] is not None and evaluate.passes(res["test"][res["chosen"]])
        if name == "gap" and res["chosen"] is not None:
            chosen = res["frames"][res["chosen"]]
            res["extra"] = {"Chosen combo, test, by pre-market volume":
                            _gap_premarket_split(chosen[chosen["period"] == "test"], U, spy_up, n_test)}
        del res["frames"]
        results[name] = res
        ch = res["chosen"]
        log.info("%s: %.0fs, chosen %s, test t %s -> %s", name, time.time() - t0,
                 grid[ch] if ch is not None else None,
                 f"{res['test'][ch]['t']:.2f}" if ch is not None else "-",
                 "PASS" if res["pass"] else "fail")

    run_date = run_date or dt.date.today().isoformat()
    out_dir = out_dir or os.path.join(data_dir, "intraday_lab", "runs")
    os.makedirs(out_dir, exist_ok=True)
    meta = dict(n_names=len(U), first=str(min(S.days[0] for S in U.values())),
                last=str(max(S.days[-1] for S in U.values())), train_sessions=n_train,
                test_sessions=n_test)
    md = report.render(run_date, results, meta)
    md_path = os.path.join(out_dir, f"{run_date}.md")
    with open(md_path, "w") as f:
        f.write(md)
    if frames:
        allf = pd.concat(frames, ignore_index=True)
        allf["day"] = allf["day"].astype(str)
        for c in ("stop", "target"):
            allf[c] = pd.to_numeric(allf[c], errors="coerce")
        allf.to_parquet(os.path.join(out_dir, f"{run_date}_trades.parquet"), index=False)
    log.info("wrote %s", md_path)
    return results


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--strategies", help="comma list of " + ",".join(strategies.GRIDS))
    ap.add_argument("--names", help="comma list of tickers (default: the live watchlist)")
    ap.add_argument("--tag", help="suffix for the report name (<date>_<tag>.md), e.g. for a "
                                  "run of one strategy beside the full scorecard")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(REPO, "data"))
    only = a.strategies.split(",") if a.strategies else None
    unknown = set(only or []) - set(strategies.GRIDS)
    if unknown:
        ap.error(f"unknown strategies: {sorted(unknown)}")
    run_date = f"{dt.date.today().isoformat()}_{a.tag}" if a.tag else None
    run(data_dir, a.names.split(",") if a.names else None, only, run_date=run_date)
    return 0


if __name__ == "__main__":
    sys.exit(main())

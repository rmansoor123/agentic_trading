"""Credit default swap indexes from actual trades: the public US swap repository (DTCC, CFTC file)
publishes every trade each evening, free. One level per index, maturity and day = the median trade.

Investment-grade indexes trade in spread; US high yield and emerging markets trade in price, turned
here into an approximate spread. A new five-year series starts every 20 March and 20 September, so
`five_year` joins daily changes within one maturity and a switch of series is never a market move.
Country and company CDS are left out: a few trades a day, many with their size hidden.
"""
from __future__ import annotations

import datetime as dt
import io
import logging
import math
import os
import zipfile
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import requests

log = logging.getLogger(__name__)
URL = "https://kgc0418-tdw-data-0.s3.amazonaws.com/cftc/eod/CFTC_CUMULATIVE_CREDITS_{}.zip"
# name in the file -> (id, coupon, recovery when quoted in price, plausible levels)
INDEXES = {"CDX.NA.IG": ("CDX_IG", 0.01, None, (10, 600)), "CDX.NA.HY": ("CDX_HY", 0.05, 0.30, (50, 125)),
           "CDX.EM": ("CDX_EM", 0.01, 0.25, (50, 115)), "ITRAXX EUROPE": ("ITRAXX_EUR", 0.01, None, (10, 600)),
           "ITRAXX EUROPE CROSSOVER": ("ITRAXX_XOVER", 0.05, None, (50, 2500)),
           "ITRAXX EUROPE SENIOR FINANCIALS": ("ITRAXX_FIN", 0.01, None, (10, 900))}
MIN_TRADES = 3
COLUMNS = ["date", "index", "expiry", "level", "trades"]
_USE = ["Action type", "Event type", "UPI FISN", "UPI Underlier Name", "Expiration Date", "Execution Timestamp",
        "Spread-Leg 1", "Spread notation-Leg 1"]


def parse(body: bytes, day: str) -> pd.DataFrame:
    z = zipfile.ZipFile(io.BytesIO(body))
    d = pd.read_csv(io.BytesIO(z.read(z.namelist()[0])), usecols=_USE, dtype=str)
    d = d[d["Action type"].eq("NEWT") & d["Event type"].eq("TRAD") & d["UPI FISN"].eq("NA/CDS Corp Idx")
          & d["UPI Underlier Name"].isin(INDEXES) & d["Execution Timestamp"].fillna("").str.startswith(day)]
    v = pd.to_numeric(d["Spread-Leg 1"].str.replace(",", ""), errors="coerce")
    v = v.where(d["Spread notation-Leg 1"].astype("float64").ne(3), v * 1e4)          # 3 = a decimal; 1 = as quoted
    d = d.assign(level=v, index=d["UPI Underlier Name"].map(lambda n: INDEXES[n][0]), expiry=d["Expiration Date"])
    lo, hi = (d["UPI Underlier Name"].map(lambda n, i=i: INDEXES[n][3][i]).astype("float64") for i in (0, 1))
    d = d[d["level"].between(lo, hi)]
    g = d.groupby(["index", "expiry"])["level"].agg(level="median", trades="size").reset_index()
    return g[g["trades"] >= MIN_TRADES].assign(date=day)[COLUMNS].reset_index(drop=True)


def fetch_day(day: str, session=None) -> pd.DataFrame | None:
    """None when the repository has no file for the day."""
    r = (session or requests).get(URL.format(day.replace("-", "_")), timeout=60)
    if r.status_code in (403, 404):
        return None
    r.raise_for_status()
    return parse(r.content, day)


def update(data_dir: str, today: str, sessions: int = 270, fetch=fetch_day, name: str = "cds", columns=COLUMNS) -> pd.DataFrame:
    """data/macro/<name>.parquet with every missing weekday of the last `sessions` added."""
    path = os.path.join(data_dir, "macro", f"{name}.parquet")
    have = pd.read_parquet(path) if os.path.exists(path) else pd.DataFrame(columns=columns)
    days = [d.strftime("%Y-%m-%d") for d in pd.bdate_range(end=pd.Timestamp(today) - pd.Timedelta(days=1), periods=sessions)]
    # days known to have nothing are asked again only while they are recent
    recent = set(days[-4:])
    first = have["date"].min() if len(have) else "9999"
    want = [d for d in days if d not in set(have["date"]) and (d in recent or d < first)]

    def one(d):
        try:
            return fetch(d)
        except Exception as e:                       # noqa: BLE001 — asked again on the next run
            log.warning("%s %s: %s", name, d, type(e).__name__)
            return None
    with ThreadPoolExecutor(6) as ex:
        got = [g for g in ex.map(one, want) if g is not None and len(g)]
    if got:
        have = pd.concat([x for x in (have, *got) if len(x)], ignore_index=True).sort_values(columns[:3])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        have.to_parquet(path + ".tmp", index=False)
        os.replace(path + ".tmp", path)
    return have


def on_the_run(day: str) -> str:
    """The maturity of the newest five-year series on a day."""
    d = dt.date.fromisoformat(day)
    if (d.month, d.day) >= (9, 20):
        return f"{d.year + 5}-12-20"
    return f"{d.year + 5}-06-20" if (d.month, d.day) >= (3, 20) else f"{d.year + 4}-12-20"


def spread_from_price(price: float, coupon: float, recovery: float, rate: float, years: float = 5.0) -> float:
    """Spread in basis points that makes a CDS with this coupon worth `price` (100 = par): one
    default rate and one interest rate throughout, paid quarterly."""
    def value(h):
        t = np.arange(0.25, years + 1e-9, 0.25)
        alive = np.exp(-h * t)
        annuity = float((0.25 * np.exp(-rate * t) * (alive + np.exp(-h * (t - 0.25))) / 2).sum())
        return 100 * (1 + (coupon - h * (1 - recovery)) * annuity)
    lo, hi = 1e-6, 5.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if value(mid) > price else (lo, mid)
    return lo * (1 - recovery) * 1e4


def five_year(cds: pd.DataFrame, rate: float = 0.045) -> dict[str, pd.Series]:
    """{index id: spread in basis points by date}, ending at today's traded level, earlier dates
    moved by the switches of series."""
    out = {}
    for name, (sid, coupon, recovery, _) in INDEXES.items():
        x = cds[cds["index"] == sid]
        if x.empty:
            continue
        p = x.pivot_table(index="date", columns="expiry", values="level").sort_index()
        if recovery is not None:
            p = p.map(lambda v: v if math.isnan(v) else spread_from_price(v, coupon, recovery, rate))
        days, level = [], []
        for d in p.index:
            e = on_the_run(d)
            if e not in p.columns or math.isnan(p.at[d, e]):
                # in the first days of a series trading is still in the one before
                old = [c for c in p.columns if c < e and not math.isnan(p.at[d, c])]
                if not old or (dt.date.fromisoformat(e) - dt.date.fromisoformat(old[-1])).days > 190:
                    continue
                e = old[-1]
            if days:
                same = p.at[days[-1], e] if e in p.columns else math.nan
                step = p.at[d, e] - same if not math.isnan(same) else math.nan
                if math.isnan(step):                 # the new series had no trade the day before: use the old one
                    was = level[-1][1]
                    step = p.at[d, was] - p.at[days[-1], was] if not math.isnan(p.at[d, was]) else 0.0
                level.append((level[-1][0] + step, e))
            else:
                level.append((p.at[d, e], e))
            days.append(d)
        if days:
            s = pd.Series([v for v, _ in level], index=days)
            out[sid] = s + (p.at[days[-1], level[-1][1]] - s.iloc[-1])
    return out

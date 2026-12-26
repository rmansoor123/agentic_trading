"""Companies whose default insurance is getting more expensive, from actual CDS trades (the public US
swap repository, SEC file, each evening, free).

Only trades that state a spread are used, on maturities near five years: about one in ten. Working the
spread out of the upfront payment was tried on 2026-12-25 and agreed with stated spreads (within 15%)
only 42% of the time, because the file does not say who paid. Trades are thin, so levels are medians over
two weeks, and a company whose quotes contradict each other is left out. Not tested as a signal.
"""
from __future__ import annotations

import io
import re
import zipfile

import pandas as pd
import requests

URL = "https://kgc0418-tdw-data-0.s3.amazonaws.com/sec/eod/SEC_CUMULATIVE_CREDITS_{}.zip"
COLUMNS = ["date", "entity", "name", "spread"]
_USE = ["Action type", "Event type", "UPI FISN", "Execution Timestamp", "Expiration Date", "Spread-Leg 1", "Spread notation-Leg 1",
        "Underlier ID-Leg 1", "Underlying Asset Name"]
_ISIN = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}\d$")
_LEGAL = re.compile(r"\b(?:inc|incorporated|corp|corporation|co|company|the|llc|lp|plc|ltd|limited|sa|ag|nv|se|group|holdings?|class [a-c]|common stock)\b")
_ARM = re.compile(r"\b(?:usa|operations|credit|finance|financial services|capital|funding)\b")
NOW, MONTH, QUARTER = (0, 10), (16, 31), (53, 68)      # sessions back: the windows each level is taken over
MIN_QUOTES, AGREE, MAX_RANGE = 2, 0.25, 8.0
WORSE_BP, WORSE_PCT = 10.0, 0.10


# the debt still trades under an earlier name
RENAMED = {"dell": "DELL"}


def key(name: str) -> str:
    name = re.sub(r"/[A-Z]{2}$", "", str(name).split(" - ")[0])          # "Marriott International Inc/MD", "X plc - Ordinary shares"
    x = re.sub(r"[^a-z0-9 ]", "", re.sub(r"[;,/&-]", " ", str(name).lower().replace(".com", " com")))
    return " ".join(_LEGAL.sub(" ", x).split())


def parse(body: bytes, day: str) -> pd.DataFrame:
    z = zipfile.ZipFile(io.BytesIO(body))
    d = pd.read_csv(io.BytesIO(z.read(z.namelist()[0])), usecols=_USE, dtype=str)
    traded = pd.to_datetime(d["Execution Timestamp"].str[:10], errors="coerce")
    years = (pd.to_datetime(d["Expiration Date"], errors="coerce") - traded).dt.days / 365.25
    spread = pd.to_numeric(d["Spread-Leg 1"].str.replace(",", ""), errors="coerce") * 1e4
    ok = (d["Action type"].eq("NEWT") & d["Event type"].eq("TRAD") & d["UPI FISN"].fillna("").str.startswith("NA/CDS Corp SN")
          & d["Spread notation-Leg 1"].astype("float64").eq(3) & years.between(4.3, 5.35) & spread.between(5, 3000)
          & (pd.Timestamp(day) - traded).dt.days.between(0, 1))
    d = d[ok].assign(spread=spread[ok], date=day)
    ids = d["Underlier ID-Leg 1"].fillna("").str.split(";")
    d["entity"] = [next((i[:6] for i in x if i and not _ISIN.match(i)), "") for x in ids]            # the reference entity's code
    names = d["Underlying Asset Name"].fillna("").str.replace(";", " ").str.strip()
    d["name"] = names.where(~names.str.match(_ISIN), "")
    return d[(d["entity"] != "") | (d["name"] != "")][COLUMNS].reset_index(drop=True)


def fetch_day(day: str) -> pd.DataFrame | None:
    r = requests.get(URL.format(day.replace("-", "_")), timeout=60)
    if r.status_code in (403, 404):
        return None
    r.raise_for_status()
    return parse(r.content, day)


def tickers(names: list[str], securities: pd.DataFrame) -> dict[str, str]:
    """{company key: ticker}: the same name, else the name without a financing arm's words. The
    biggest listing wins."""
    s = securities[securities["type"] == "common"].sort_values("market_cap", ascending=False)
    book = pd.Series(s["ticker"].to_numpy(), index=[key(n) for n in s["name"].fillna("")])
    book = book[(book.index != "") & ~book.index.duplicated()]
    out = {}
    for n in names:
        short = " ".join(_ARM.sub(" ", n).split())
        t = RENAMED.get(n) or book.get(n) or (book.get(short) if short else None)
        if t:
            out[n] = t
    return out


def _level(q: pd.DataFrame) -> float | None:
    if len(q) < MIN_QUOTES:
        return None
    m = float(q["spread"].median())
    return m if ((q["spread"] / m - 1).abs() <= AGREE).mean() >= 0.75 else None


def companies(quotes: pd.DataFrame, securities: pd.DataFrame, closes: pd.DataFrame) -> dict:
    """Level now, a month and three months ago, for every company quoted enough. closes: one
    column a ticker, oldest first."""
    q = quotes.copy()
    known = q[(q["name"] != "") & (q["entity"] != "")].groupby("entity")["name"].agg(lambda s: s.mode().iloc[0])
    q["name"] = q["entity"].map(known).fillna(q["name"])
    q["key"] = q["name"].map(key)
    q = q[q["key"] != ""]
    days = sorted(q["date"].unique())[::-1]

    def window(g, w):
        return g[g["date"].isin(days[w[0]:w[1]])]
    tick = tickers(sorted(q["key"].unique()), securities)
    rows, dropped = [], 0
    for k, g in q.groupby("key"):
        recent = g[g["date"].isin(days[:QUARTER[1]])]
        now = _level(window(g, NOW))
        if now is None:
            continue
        if recent["spread"].max() / recent["spread"].min() > MAX_RANGE:
            dropped += 1
            continue
        month, quarter = _level(window(g, MONTH)), _level(window(g, QUARTER))
        t = tick.get(k) if tick.get(k) in closes else None              # a stock that stopped trading is not offered
        px = closes[t].dropna() if t else pd.Series(dtype="float64")
        r = {"name": g["name"].mode().iloc[0].title() if g["name"].mode().iloc[0].isupper() else g["name"].mode().iloc[0], "ticker": t, "spread": now,
             "month": month and now - month, "month_pct": month and now / month - 1, "quarter": quarter and now - quarter,
             "quarter_pct": quarter and now / quarter - 1, "quotes": int(len(window(g, NOW))), "last": str(g["date"].max()),
             "stock_month": float(px.iloc[-1] / px.iloc[-22] - 1) if len(px) > 21 else None}
        def rose(k):
            return r[k] is not None and r[k] >= WORSE_BP and r[f"{k}_pct"] >= WORSE_PCT
        easing = month is not None and r["month_pct"] <= -0.05          # up over the quarter but already coming back
        r["worse"] = rose("month") or (rose("quarter") and not easing)
        r["better"] = month is not None and r["month"] <= -WORSE_BP and r["month_pct"] <= -WORSE_PCT
        r["quiet_stock"] = bool(month and r["month"] >= WORSE_BP and r["month_pct"] >= WORSE_PCT and r["stock_month"] is not None and r["stock_month"] > -0.03)
        rows.append(r)
    rows.sort(key=lambda r: (not r["worse"], -max(r["month_pct"] or -9, r["quarter_pct"] or -9)))
    return {"rows": rows, "as_of": days[0] if days else None, "contradictory": dropped}

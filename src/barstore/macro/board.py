"""The markets board: every asset class over the same periods, each move also measured against what is
normal for that market. Information only: nothing here enters the macro score."""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

PERIODS = [("1D", 1), ("3D", 3), ("5D", 5), ("10D", 10), ("1M", 21), ("3M", 63), ("6M", 126), ("1Y", 252)]
UNUSUAL = 2.0
STALE_DAYS = 5
# (id, name, how it is fetched, unit). unit: pct = percent change; bp = basis points of a yield or
# spread in percent; bps = already in basis points; pts = points
GROUPS: list[tuple[str, list[tuple[str, str, str, str]]]] = [
    ("US stocks", [("SPY", "S&P 500", "fund", "pct"), ("QQQ", "Nasdaq 100", "fund", "pct"), ("MDY", "Mid caps (S&P 400)", "fund", "pct"), ("IWM", "Small caps (Russell 2000)", "fund", "pct"),
                   ("RSP", "S&P 500, equal weight", "fund", "pct"), ("DIA", "Dow Jones", "fund", "pct"),
                   ("SPMO", "S&P 500 momentum (SPMO)", "fund", "pct"), ("QQQM", "Nasdaq 100, lower fee (QQQM)", "fund", "pct"), ("QQQI", "Nasdaq 100, option income (QQQI)", "fund", "pct")]),
    ("World stocks", [("STOXX50E.INDX", "Euro Stoxx 50", "eod", "pct"), ("GDAXI.INDX", "Germany DAX", "eod", "pct"), ("FCHI.INDX", "France CAC 40", "eod", "pct"),
                      ("ISF.LSE", "UK FTSE 100 (fund)", "eod", "pct"), ("N225.INDX", "Japan Nikkei 225", "eod", "pct"), ("SSEC.INDX", "China Shanghai", "eod", "pct"),
                      ("HSI.INDX", "Hong Kong Hang Seng", "eod", "pct"), ("KS11.INDX", "Korea KOSPI", "eod", "pct"), ("TWII.INDX", "Taiwan TAIEX", "eod", "pct"),
                      ("NSEI.INDX", "India Nifty 50", "eod", "pct"), ("AXJO.INDX", "Australia ASX 200", "eod", "pct"), ("GSPTSE.INDX", "Canada TSX", "eod", "pct"),
                      ("BVSP.INDX", "Brazil Bovespa", "eod", "pct"), ("MXX.INDX", "Mexico IPC", "eod", "pct")]),
    ("Government bond yields", [("US3M.GBOND", "US 3-month", "eod", "bp"), ("US2Y.GBOND", "US 2-year", "eod", "bp"), ("US5Y.GBOND", "US 5-year", "eod", "bp"),
                                ("US10Y.GBOND", "US 10-year", "eod", "bp"), ("US30Y.GBOND", "US 30-year", "eod", "bp"),
                                ("DE10Y.GBOND", "Germany 10-year", "eod", "bp"), ("UK10Y.GBOND", "UK 10-year", "eod", "bp"), ("FR10Y.GBOND", "France 10-year", "eod", "bp"),
                                ("IT10Y.GBOND", "Italy 10-year", "eod", "bp"), ("JP10Y.GBOND", "Japan 10-year", "eod", "bp"), ("CN10Y.GBOND", "China 10-year", "eod", "bp"),
                                ("IN10Y.GBOND", "India 10-year", "eod", "bp"), ("BR10Y.GBOND", "Brazil 10-year", "eod", "bp")]),
    ("Curves and country gaps", [("US10Y.GBOND-US2Y.GBOND", "US 10-year minus 2-year", "gap", "bp"), ("US30Y.GBOND-US5Y.GBOND", "US 30-year minus 5-year", "gap", "bp"),
                                 ("IT10Y.GBOND-DE10Y.GBOND", "Italy minus Germany, 10-year", "gap", "bp"), ("FR10Y.GBOND-DE10Y.GBOND", "France minus Germany, 10-year", "gap", "bp"),
                                 ("US10Y.GBOND-DE10Y.GBOND", "US minus Germany, 10-year", "gap", "bp"), ("US10Y.GBOND-JP10Y.GBOND", "US minus Japan, 10-year", "gap", "bp")]),
    ("Default insurance (CDS, 5-year)", [("CDX_IG", "US investment grade (CDX IG)", "cds", "bps"), ("CDX_HY", "US high yield (CDX HY), approx.", "cds", "bps"),
                                         ("CDX_EM", "Emerging markets (CDX EM), approx.", "cds", "bps"), ("ITRAXX_EUR", "Europe investment grade (iTraxx)", "cds", "bps"),
                                         ("ITRAXX_XOVER", "Europe high yield (Crossover)", "cds", "bps"), ("ITRAXX_FIN", "Europe senior banks", "cds", "bps")]),
    ("Corporate bond spreads", [("IG_OAS", "US investment grade", "fred", "bp"), ("BBB_OAS", "US BBB", "fred", "bp"), ("HY_OAS", "US high yield", "fred", "bp"),
                                ("CCC_OAS", "US CCC and lower", "fred", "bp"), ("EM_OAS", "Emerging-market companies", "fred", "bp"), ("EURO_HY_OAS", "Euro high yield", "fred", "bp")]),
    ("Commodities", [("USO", "US oil (USO)", "fund", "pct"), ("BNO", "Brent oil (BNO)", "fund", "pct"), ("UNG", "Natural gas (UNG)", "fund", "pct"),
                     ("GLD", "Gold (GLD)", "fund", "pct"), ("SLV", "Silver (SLV)", "fund", "pct"), ("CPER", "Copper (CPER)", "fund", "pct"),
                     ("DBA", "Farm goods (DBA)", "fund", "pct"), ("URA", "Uranium miners (URA)", "fund", "pct"), ("BCOM.INDX", "Bloomberg commodity index", "eod", "pct")]),
    ("Dollar and crypto", [("DXY.INDX", "Dollar index", "eod", "pct"), ("BTC-USD.CC", "Bitcoin", "eod", "pct"), ("ETH-USD.CC", "Ether", "eod", "pct")]),
    ("Volatility", [("VIX.INDX", "VIX (US stocks)", "eod", "pts"), ("VVIX.INDX", "VVIX (volatility of VIX)", "eod", "pts"), ("MOVE.INDX", "MOVE (US Treasuries)", "eod", "pts")]),
]
ASSETS = {a: (n, how, unit, g) for g, rows in GROUPS for a, n, how, unit in rows}
FUNDS = [a for a, v in ASSETS.items() if v[1] == "fund"]
EOD = [a for a, v in ASSETS.items() if v[1] == "eod"]
FRED = [a for a, v in ASSETS.items() if v[1] == "fred"]
TWINS = {"QQQM", "QQQI"}                          # these follow QQQ, which already stands for them among the unusual moves
# a rise in these is bad for risk, so the page colours it red
WORSE_UP = {"Government bond yields", "Default insurance (CDS, 5-year)", "Corporate bond spreads", "Volatility"}

STRAIN = {"IT10Y.GBOND-DE10Y.GBOND", "FR10Y.GBOND-DE10Y.GBOND"}      # as is a wider gap over Germany


def clean(s: pd.Series) -> pd.Series:
    """One positive-or-negative number a weekday, oldest first, ISO dates."""
    s = pd.to_numeric(s, errors="coerce").dropna()
    s.index = s.index.astype(str)
    s = s[~s.index.duplicated(keep="last")].sort_index()
    return s[pd.to_datetime(s.index).dayofweek < 5].astype("float64")


def moves(s: pd.Series, unit: str) -> dict:
    """Change over every period and since the year began, each with `z`: the move divided by what
    is normal for that many days (a year of daily changes). Also the place in the year's range."""
    scale = {"bp": 100.0}.get(unit, 1.0)
    pct = unit == "pct"
    daily = (s.pct_change() if pct else s.diff() * scale).iloc[1:]

    def change(then):
        return float(s.iloc[-1] / then - 1) if pct else float((s.iloc[-1] - then) * scale)
    out, z = {}, {}
    for k, n in PERIODS:
        if len(s) <= n:
            out[k] = z[k] = None
            continue
        out[k] = change(s.iloc[-1 - n])
        sd = float(daily.iloc[-252 - n:-n].std()) if len(daily) - n >= 60 else float("nan")
        z[k] = out[k] / (sd * np.sqrt(n)) if sd > 0 else None
    before = s[s.index < s.index[-1][:4] + "-01-01"]
    out["YTD"], z["YTD"] = (change(before.iloc[-1]) if len(before) else None), None
    year = s.tail(252)
    hi, lo = float(year.max()), float(year.min())
    return {"level": float(s.iloc[-1]), "date": str(s.index[-1]), "moves": out, "z": z,
            "range": (float(s.iloc[-1]) - lo) / (hi - lo) if hi > lo and len(year) >= 200 else None}


def series_of(asset: str, raw: dict[str, pd.Series]) -> pd.Series | None:
    if ASSETS[asset][1] != "gap":
        return raw.get(asset)
    a, b = (raw.get(x) for x in asset.split("-"))
    if a is None or b is None:
        return None
    j = pd.concat([a, b], axis=1, join="inner").dropna()
    return j.iloc[:, 0] - j.iloc[:, 1]


def build(raw: dict[str, pd.Series], today: str, early: pd.Series | None = None) -> dict:
    """raw: {asset id: values by date}. early: this morning's prices of US funds."""
    groups, missing = [], []
    for g, rows in GROUPS:
        out = []
        for a, name, how, unit in rows:
            s = series_of(a, raw)
            s = clean(s) if s is not None else None
            if s is None or len(s) < 30:
                missing.append(name)
                continue
            r = {"id": a, "name": name, "unit": unit, "worse_up": g in WORSE_UP or a in STRAIN, **moves(s, unit)}
            r["stale"] = (pd.Timestamp(today) - pd.Timestamp(r["date"])).days > STALE_DAYS
            r["now"] = float(early[a] / s.iloc[-1] - 1) if how == "fund" and early is not None and a in early.index else None
            out.append(r)
        groups.append({"name": g, "rows": out})
    return {"periods": [k for k, _ in PERIODS] + ["YTD"], "groups": groups, "missing": missing, "unusual": unusual(groups)}


def unusual(groups: list[dict], limit: int = 8) -> list[dict]:
    """The moves furthest from normal over a day, a week or a month: one a market, biggest first."""
    out = []
    for g in groups:
        for r in g["rows"]:
            k = max((k for k in ("1D", "5D", "1M") if r["z"][k] is not None), key=lambda k: abs(r["z"][k]), default=None)
            if k and abs(r["z"][k]) >= UNUSUAL and not r["stale"] and r["id"] not in TWINS:
                out.append({"name": r["name"], "group": g["name"], "worse_up": r["worse_up"], "unit": r["unit"], "period": k, "move": r["moves"][k], "z": r["z"][k]})
    return sorted(out, key=lambda x: -abs(x["z"]))[:limit]


def store(data_dir: str, raw: dict[str, pd.Series], fetched_at: str) -> None:
    """data/macro/markets.parquet: asset, date, value, fetched_at. New values replace old ones for the
    same day; days a source no longer sends are kept."""
    path = os.path.join(data_dir, "macro", "markets.parquet")
    new = pd.concat([pd.DataFrame({"asset": a, "date": s.index.astype(str), "value": s.to_numpy(dtype="float64")})
                     for a, s in raw.items() if s is not None and len(s)], ignore_index=True).assign(fetched_at=fetched_at)
    if os.path.exists(path):
        old = pd.read_parquet(path)
        same = new.merge(old, on=["asset", "date"], how="left", suffixes=("", "_old"))
        keep = same["value"].eq(same["value_old"])                      # an unchanged value keeps its first date
        new["fetched_at"] = same["fetched_at_old"].where(keep, new["fetched_at"]).to_numpy()
        new = pd.concat([old, new], ignore_index=True)
    new = new.drop_duplicates(["asset", "date"], keep="last").sort_values(["asset", "date"])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new.to_parquet(path + ".tmp", index=False)
    os.replace(path + ".tmp", path)


def load(data_dir: str) -> dict[str, pd.Series]:
    path = os.path.join(data_dir, "macro", "markets.parquet")
    if not os.path.exists(path):
        return {}
    return {a: g.set_index("date")["value"] for a, g in pd.read_parquet(path).groupby("asset")}

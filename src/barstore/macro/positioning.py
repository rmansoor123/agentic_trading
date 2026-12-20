"""Free positioning data for the macro lab (spec docs/superpowers/specs/2026-12-19-flow-sources-design.md §2).

* SqueezeMetrics DIX (dark-pool buying index) and GEX (dealer gamma exposure), daily since
  2011. A value dated d is computed after d's close -> used from the next session.
* CFTC Traders in Financial Futures, E-mini S&P 500: asset-manager and leveraged-fund net
  positions as a share of open interest. Positions are as of Tuesday and released Friday
  3:30 PM ET -> used from the following Monday (report date + 6 calendar days).

Rows go to data/macro/series.parquet in the macro series format (series, date, value,
available, source), so the macro lab reads them with the same point-in-time `asof`.
"""
from __future__ import annotations

import datetime as dt
import io
import zipfile

import pandas as pd

from barstore.macro.series import SERIES_COLUMNS, available_dates

DIX_URL = "https://squeezemetrics.com/monitor/static/DIX.csv"
CFTC_HIST_URL = "https://www.cftc.gov/files/dea/history/fin_fut_txt_2006_2016.zip"
CFTC_YEAR_URL = "https://www.cftc.gov/files/dea/history/fut_fin_txt_{year}.zip"
CFTC_FIRST_YEAR_FILE = 2017
ES_CODE = "13874A"                        # E-mini S&P 500, CME
COT_LAG = "6d"                            # Tuesday positions, usable the next Monday
HEADERS = {"User-Agent": "Agentic_Trading research"}


def parse_dix(text: str) -> pd.DataFrame:
    d = pd.read_csv(io.StringIO(text))
    d["date"] = pd.to_datetime(d["date"]).dt.strftime("%Y-%m-%d")
    out = []
    for col, sid in (("dix", "DIX"), ("gex", "GEX")):
        s = d[["date", col]].dropna().rename(columns={col: "value"})
        s = s.assign(series=sid, available=available_dates(s["date"], "session"),
                     source="squeezemetrics")
        out.append(s[SERIES_COLUMNS])
    return pd.concat(out, ignore_index=True)


def parse_tff(raw: bytes, code: str = ES_CODE) -> pd.DataFrame:
    """One zip of the TFF futures-only report -> report date, open interest and the long /
    short positions of asset managers and leveraged funds for one contract."""
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        name = z.namelist()[0]
        df = pd.read_csv(z.open(name), low_memory=False,
                         dtype={"CFTC_Contract_Market_Code": str})
    df.columns = [c.strip() for c in df.columns]
    df = df[df["CFTC_Contract_Market_Code"].astype(str).str.strip() == code]
    keep = {"Report_Date_as_YYYY-MM-DD": "date", "Open_Interest_All": "oi",
            "Asset_Mgr_Positions_Long_All": "am_long", "Asset_Mgr_Positions_Short_All": "am_short",
            "Lev_Money_Positions_Long_All": "lev_long", "Lev_Money_Positions_Short_All": "lev_short"}
    out = df[list(keep)].rename(columns=keep)
    out["date"] = pd.to_datetime(out["date"], format="mixed").dt.strftime("%Y-%m-%d")
    for c in ("oi", "am_long", "am_short", "lev_long", "lev_short"):
        out[c] = pd.to_numeric(out[c], errors="coerce")
    return out


def tff_series(pos: pd.DataFrame) -> pd.DataFrame:
    p = pos.drop_duplicates("date", keep="last").sort_values("date")
    p = p[p["oi"] > 0]
    out = []
    for sid, num in (("COT_ES_ASSETMGR_NET", p["am_long"] - p["am_short"]),
                     ("COT_ES_LEVFUND_NET", p["lev_long"] - p["lev_short"])):
        s = pd.DataFrame({"series": sid, "date": p["date"], "value": (num / p["oi"]).to_numpy()})
        s["available"] = available_dates(s["date"], COT_LAG)
        s["source"] = "cftc"
        out.append(s[SERIES_COLUMNS])
    return pd.concat(out, ignore_index=True)


def fetch_dix(session, timeout: float = 60) -> pd.DataFrame:
    r = session.get(DIX_URL, headers=HEADERS, timeout=timeout)
    r.raise_for_status()
    return parse_dix(r.text)


def fetch_tff(session, through_year: int | None = None, timeout: float = 120) -> pd.DataFrame:
    through_year = through_year or dt.date.today().year
    urls = [CFTC_HIST_URL] + [CFTC_YEAR_URL.format(year=y)
                              for y in range(CFTC_FIRST_YEAR_FILE, through_year + 1)]
    parts = []
    for u in urls:
        r = session.get(u, headers=HEADERS, timeout=timeout)
        if r.status_code == 404 and u.endswith(f"{through_year}.zip"):
            continue                       # the new year's file appears after its first report
        r.raise_for_status()
        parts.append(parse_tff(r.content))
    return tff_series(pd.concat(parts, ignore_index=True))

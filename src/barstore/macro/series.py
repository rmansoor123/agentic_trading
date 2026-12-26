"""Macro series: FRED first, an EODHD fallback where one exists, each value stamped with the
first date a decision may use it (spec docs/superpowers/specs/2026-12-19-market-view-design.md, A1).

Point-in-time rule. A daily value dated d is the close of d; it is used from the next
session (d + 1 business day), never the same day. Weekly series are used from their release
date: NFCI (week ending Friday) is released the following Wednesday, ICSA (week ending
Saturday) the following Thursday — both observation + 5 calendar days. The broad dollar index
(Fed H.10) is released weekly and WTI spot (EIA) with a lag of days, so both are lagged 7
calendar days.

FRED is read from the keyless CSV endpoint, or the official API when FRED_API_KEY is set.
The CSV endpoint sits behind a bot screen that sometimes answers "Access Denied"; then the
EODHD fallback (when the series has one) is used and the row's `source` says so.
"""
from __future__ import annotations

import io
import logging
import os
import time
from dataclasses import dataclass

import pandas as pd
import requests

from ..redact import hide_tokens

log = logging.getLogger(__name__)

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv"
FRED_API = "https://api.stlouisfed.org/fred/series/observations"
EODHD_EOD = "https://eodhd.com/api/eod"
_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
SERIES_COLUMNS = ["series", "date", "value", "available", "source"]


@dataclass(frozen=True)
class SeriesSpec:
    id: str
    fred: str | None
    lag: str                 # "session" (next business day) or "<n>d" (calendar days)
    eodhd: str | None = None
    note: str = ""


SERIES: dict[str, SeriesSpec] = {s.id: s for s in [
    SeriesSpec("VIX", "VIXCLS", "session", "VIX.INDX", "CBOE VIX"),
    SeriesSpec("UST10Y", "DGS10", "session", "US10Y.GBOND", "10-year Treasury yield"),
    SeriesSpec("UST2Y", "DGS2", "session", "US2Y.GBOND", "2-year Treasury yield"),
    SeriesSpec("UST3M", "DTB3", "session", "US3M.GBOND", "3-month Treasury yield"),
    SeriesSpec("CURVE_10Y3M", "T10Y3M", "session", None, "10y minus 3m"),
    SeriesSpec("HY_OAS", "BAMLH0A0HYM2", "session", None, "high-yield OAS"),
    SeriesSpec("IG_OAS", "BAMLC0A0CM", "session", None, "investment-grade OAS"),
    SeriesSpec("BAA_SPREAD", "BAA10Y", "session", None, "Moody's Baa minus 10y"),
    SeriesSpec("DOLLAR", "DTWEXBGS", "7d", None, "broad dollar index (H.10)"),
    SeriesSpec("DXY", None, "session", "DXY.INDX", "ICE dollar index"),
    SeriesSpec("OIL", "DCOILWTICO", "7d", None, "WTI spot"),
    SeriesSpec("BREAKEVEN_10Y", "T10YIE", "session", None, "10y breakeven inflation"),
    SeriesSpec("NFCI", "NFCI", "5d", None, "Chicago Fed financial conditions (week ending Fri)"),
    SeriesSpec("CLAIMS", "ICSA", "5d", None, "initial jobless claims (week ending Sat)"),
    # the macro view (barstore.macro.view); monthly lags run from the first of the data month
    SeriesSpec("BRENT", "DCOILBRENTEU", "7d", None, "Brent spot"),
    SeriesSpec("REAL_10Y", "DFII10", "session", None, "10-year inflation-protected yield"),
    SeriesSpec("VIX3M", "VXVCLS", "session", "VIX3M.INDX", "CBOE 3-month VIX"),
    SeriesSpec("MOVE", None, "session", "MOVE.INDX", "Treasury bond volatility"),
    SeriesSpec("FED_ASSETS", "WALCL", "2d", None, "Fed balance sheet, $m (Wednesday)"),
    SeriesSpec("TGA", "WTREGEN", "2d", None, "Treasury cash at the Fed, $m (week to Wednesday)"),
    SeriesSpec("RRP", "RRPONTSYD", "session", None, "overnight reverse repo, $bn"),
    SeriesSpec("CLAIMS_4W", "IC4WSA", "5d", None, "initial claims, 4-week mean"),
    SeriesSpec("SAHM", "SAHMREALTIME", "40d", None, "Sahm recession indicator"),
    SeriesSpec("CORE_CPI", "CPILFESL", "45d", None, "core CPI index"),
    SeriesSpec("BBB_OAS", "BAMLC0A4CBBB", "session", None, "US BBB corporate spread"),
    SeriesSpec("CCC_OAS", "BAMLH0A3HYC", "session", None, "US CCC and lower corporate spread"),
    SeriesSpec("EM_OAS", "BAMLEMCBPIOAS", "session", None, "emerging-market corporate spread"),
    SeriesSpec("EURO_HY_OAS", "BAMLHE00EHYIOAS", "session", None, "euro high-yield spread"),
    SeriesSpec("PERMITS", "PERMIT", "50d", None, "building permits, thousands a year"),
]}


def available_dates(dates: pd.Series, lag: str) -> pd.Series:
    """The first date each observation may be used (ISO strings in, ISO strings out)."""
    d = pd.to_datetime(dates)
    if lag == "session":
        out = d + pd.offsets.BDay(1)
    elif lag.endswith("d"):
        out = d + pd.Timedelta(days=int(lag[:-1]))
    else:
        raise ValueError(f"unknown lag {lag!r}")
    return out.dt.strftime("%Y-%m-%d")


def parse_fred_csv(text: str) -> pd.DataFrame:
    """(date, value) from a fredgraph.csv body; FRED writes '.' (or blank) for no value."""
    if not text.lstrip().lower().startswith(("observation_date", "date")):
        raise ValueError("not a FRED CSV (blocked or error page)")
    df = pd.read_csv(io.StringIO(text), dtype=str)
    df.columns = ["date", "value"]
    df["value"] = pd.to_numeric(df["value"].str.strip(), errors="coerce")
    return df.dropna(subset=["value"]).reset_index(drop=True)


class FredUnavailable(RuntimeError):
    """FRED refused or did not answer — the rest of this run skips it."""


def fetch_fred(series_id: str, session=None, api_key: str | None = None,
               retries: int = 2, pause: float = 5.0, timeout: float = 30) -> pd.DataFrame:
    get = (session or requests).get
    last = None
    for attempt in range(retries):
        try:
            if api_key:
                with hide_tokens():
                    r = get(FRED_API, params={"series_id": series_id, "api_key": api_key,
                                              "file_type": "json"}, timeout=timeout)
                    r.raise_for_status()
                obs = r.json().get("observations", [])
                df = pd.DataFrame(obs)[["date", "value"]] if obs else \
                    pd.DataFrame(columns=["date", "value"])
                df["value"] = pd.to_numeric(df["value"], errors="coerce")
                return df.dropna(subset=["value"]).reset_index(drop=True)
            r = get(FRED_CSV, params={"id": series_id}, timeout=timeout,
                    headers={"User-Agent": _UA})
            if getattr(r, "status_code", 200) == 403:     # bot screen: retrying won't help
                raise FredUnavailable(f"FRED {series_id}: 403 Access Denied")
            r.raise_for_status()
            return parse_fred_csv(r.text)
        except FredUnavailable:
            raise
        except requests.exceptions.Timeout as e:    # a silent block: do not wait again
            raise FredUnavailable(f"FRED {series_id}: no answer ({e})") from e
        except Exception as e:                      # noqa: BLE001 — retried, then raised
            last = e
            time.sleep(pause * (attempt + 1))
    raise RuntimeError(f"FRED {series_id}: {last}")


def fetch_eodhd(symbol: str, token: str, session=None, start: str = "1960-01-01") -> pd.DataFrame:
    get = (session or requests).get
    with hide_tokens():
        r = get(f"{EODHD_EOD}/{symbol}", params={"api_token": token, "fmt": "json",
                                                 "from": start}, timeout=60)
        r.raise_for_status()
    rows = r.json()
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=["date", "value"])
    return df[["date", "close"]].rename(columns={"close": "value"}).dropna()


def stamp(spec: SeriesSpec, df: pd.DataFrame, source: str) -> pd.DataFrame:
    out = df[["date", "value"]].copy()
    out["date"] = pd.to_datetime(out["date"]).dt.strftime("%Y-%m-%d")
    out["value"] = out["value"].astype("float64")
    out["series"] = spec.id
    out["available"] = available_dates(out["date"], spec.lag)
    out["source"] = source
    return out[SERIES_COLUMNS].sort_values("date").reset_index(drop=True)


def fetch_series(spec: SeriesSpec, eodhd_token: str | None = None, session=None,
                 fred_api_key: str | None = None, pause: float = 5.0,
                 use_fred: bool = True) -> pd.DataFrame:
    """One series, FRED first then the EODHD fallback. Raises when neither works; a
    FredUnavailable from FRED is re-raised only when there is no fallback to try."""
    errors = []
    if spec.fred and use_fred:
        try:
            return stamp(spec, fetch_fred(spec.fred, session, fred_api_key, pause=pause), "fred")
        except FredUnavailable as e:
            if not (spec.eodhd and eodhd_token):
                raise
            errors.append(str(e))
        except Exception as e:                      # noqa: BLE001
            errors.append(str(e))
    elif spec.fred:
        errors.append("FRED skipped (unavailable this run)")
    if spec.eodhd and eodhd_token:
        try:
            df = fetch_eodhd(spec.eodhd, eodhd_token, session)
            if not df.empty:
                return stamp(spec, df, "eodhd")
            errors.append(f"EODHD {spec.eodhd}: empty")
        except Exception as e:                      # noqa: BLE001
            errors.append(f"EODHD {spec.eodhd}: {e}")
    raise RuntimeError(f"{spec.id}: " + "; ".join(errors or ["no source"]))


class SeriesStore:
    """data/macro/series.parquet — a series is replaced whole on each successful fetch; a
    failed fetch keeps what was stored."""

    def __init__(self, data_dir: str):
        self.path = os.path.join(data_dir, "macro", "series.parquet")

    def read(self) -> pd.DataFrame:
        if os.path.exists(self.path):
            return pd.read_parquet(self.path)
        return pd.DataFrame(columns=SERIES_COLUMNS)

    def replace(self, frames: list[pd.DataFrame]) -> pd.DataFrame:
        cur = self.read()
        if frames:
            new = pd.concat(frames, ignore_index=True)
            cur = pd.concat([cur[~cur["series"].isin(set(new["series"]))], new],
                            ignore_index=True)
        cur = cur.sort_values(["series", "date"]).reset_index(drop=True)
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        cur.to_parquet(tmp, index=False)
        os.replace(tmp, self.path)
        return cur


def derive_curve(stored: pd.DataFrame) -> pd.DataFrame:
    """CURVE_10Y3M as UST10Y - UST3M on dates both exist, usable when both are."""
    a = stored[stored["series"] == "UST10Y"].set_index("date")
    b = stored[stored["series"] == "UST3M"].set_index("date")
    j = a[["value", "available"]].join(b[["value", "available"]], how="inner",
                                       lsuffix="_l", rsuffix="_s")
    if j.empty:
        return pd.DataFrame(columns=SERIES_COLUMNS)
    out = pd.DataFrame({"series": "CURVE_10Y3M", "date": j.index,
                        "value": j["value_l"] - j["value_s"],
                        "available": j[["available_l", "available_s"]].max(axis=1),
                        "source": "derived"})
    return out[SERIES_COLUMNS].reset_index(drop=True)


def update_all(data_dir: str, eodhd_token: str | None, fred_api_key: str | None = None,
               ids=None, session=None, pause: float = 5.0, progress=log.info) -> dict:
    store = SeriesStore(data_dir)
    frames, report = [], {}
    sess = session or requests.Session()
    fred_ok = True
    for sid in (ids or SERIES):
        spec = SERIES[sid]
        try:
            df = fetch_series(spec, eodhd_token, sess, fred_api_key, pause=pause,
                              use_fred=fred_ok)
            if fred_ok and spec.fred and df["source"].iloc[0] != "fred":
                fred_ok = False                     # it fell back: FRED is not answering
            frames.append(df)
            report[sid] = f"{df['source'].iloc[0]} {len(df)} rows {df['date'].iloc[0]}..{df['date'].iloc[-1]}"
        except FredUnavailable as e:
            fred_ok = False
            report[sid] = f"FAILED ({e}) — stored copy kept"
        except Exception as e:                      # noqa: BLE001 — keep the stored copy
            report[sid] = f"FAILED ({e}) — stored copy kept"
        progress(f"{sid}: {report[sid]}")
        time.sleep(1.0 if session is None else 0)
    cur = store.replace(frames)
    if report.get("CURVE_10Y3M", "").startswith("FAILED") and \
            not (cur["series"] == "CURVE_10Y3M").any():
        d = derive_curve(cur)
        if not d.empty:
            store.replace([d])
            report["CURVE_10Y3M"] = f"derived {len(d)} rows from UST10Y - UST3M"
            progress(f"CURVE_10Y3M: {report['CURVE_10Y3M']}")
    return report


def asof(series: pd.DataFrame, series_id: str, dates) -> pd.Series:
    """The latest value of `series_id` usable on each date (by its `available` stamp)."""
    s = series[series["series"] == series_id][["available", "value"]].sort_values("available")
    idx = pd.Index(sorted(dates))
    if s.empty:
        return pd.Series(float("nan"), index=idx)
    s = s.drop_duplicates("available", keep="last")
    left = pd.DataFrame({"d": pd.to_datetime(idx)})
    right = pd.DataFrame({"d": pd.to_datetime(s["available"]), "value": s["value"].to_numpy()})
    m = pd.merge_asof(left, right, on="d", direction="backward")
    return pd.Series(m["value"].to_numpy(), index=idx)

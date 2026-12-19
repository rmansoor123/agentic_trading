"""FINRA's free short-selling data: daily short-sale volume and bi-monthly short interest.

Daily short-sale volume (Reg SHO)
    https://cdn.finra.org/equity/regsho/daily/CNMSshvol<YYYYMMDD>.txt — the consolidated
    NMS file, pipe-delimited, one row per symbol:
        Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market
    Available from 2018-08-01 (earlier days answer 403; the per-facility files that go
    further back are not consolidated). Published the same evening, ~6 PM ET.

    TotalVolume is only the volume FINRA's facilities saw (off-exchange: the TRFs and the
    ORF), NOT the consolidated tape. So `short_ratio` = ShortVolume / TotalVolume is the
    share of off-exchange volume that was sold short, and `short_of_consolidated` =
    ShortVolume / our daily volume is the same short volume against every venue. Both
    are kept; they answer different questions and neither is "the short ratio".

    Point in time: the file for day D appears after D's close, so it is used from D+1
    (see `SHORT_VOLUME_LAG`).

Short interest
    api.finra.org/data/group/otcMarket/name/consolidatedShortInterest (public, no key),
    partitioned by settlement date — every request names one. Settlement dates are the
    15th and the last business day of each month (rolled back to a business day);
    history starts at 2017-12-29. The dataset carries no publication date. FINRA
    disseminates about seven business days after settlement, so a row is used only from
    `PUBLICATION_LAG_SESSIONS` sessions after its settlement date (one session of slack).

Symbols: FINRA writes share classes with a slash (BF/B); the store uses a dash (BF-B).
"""
from __future__ import annotations

import datetime as dt
import io
import json
import os
import time

import numpy as np
import pandas as pd

REGSHO_URL = "https://cdn.finra.org/equity/regsho/daily/CNMSshvol{day}.txt"
REGSHO_FIRST_DAY = "2018-08-01"
SHORT_VOLUME_LAG = 1                       # sessions: day D's file is usable on D+1
SI_URL = "https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest"
SI_FIRST_SETTLEMENT = "2017-12-29"
SI_PAGE = 5000
PUBLICATION_LAG_SESSIONS = 8               # ~7 business days to dissemination, +1 slack
SI_FIELDS = ["settlementDate", "symbolCode", "currentShortPositionQuantity",
             "previousShortPositionQuantity", "averageDailyVolumeQuantity",
             "daysToCoverQuantity", "marketClassCode", "stockSplitFlag", "revisionFlag"]
SHORT_VOLUME_COLUMNS = ["date", "ticker", "short_volume", "short_exempt_volume",
                        "finra_volume", "markets"]
SHORT_INTEREST_COLUMNS = ["settlement_date", "available_from", "ticker", "short_interest",
                          "prev_short_interest", "finra_avg_daily_volume",
                          "finra_days_to_cover", "market", "split_flag", "revision_flag"]
_HEADERS = {"User-Agent": "Agentic_Trading research (contact: repository owner)"}


def store_symbol(sym: str) -> str:
    return str(sym).strip().replace("/", "-")


# ---- daily short-sale volume ------------------------------------------------------
def regsho_url(day: str) -> str:
    return REGSHO_URL.format(day=day.replace("-", ""))


def parse_regsho(text: str) -> pd.DataFrame:
    """One CNMS file -> SHORT_VOLUME_COLUMNS. Volumes can be fractional (FINRA reports
    fractional-share trades since 2023)."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines or not lines[0].startswith("Date|"):
        raise ValueError("not a Reg SHO short-volume file")
    df = pd.read_csv(io.StringIO("\n".join(lines)), sep="|", dtype={"Symbol": str, "Date": str})
    df = df[df["Date"].str.fullmatch(r"\d{8}", na=False)]      # drops any trailer line
    out = pd.DataFrame({
        "date": pd.to_datetime(df["Date"], format="%Y%m%d").dt.strftime("%Y-%m-%d"),
        "ticker": df["Symbol"].map(store_symbol),
        "short_volume": pd.to_numeric(df["ShortVolume"], errors="coerce"),
        "short_exempt_volume": pd.to_numeric(df.get("ShortExemptVolume"), errors="coerce"),
        "finra_volume": pd.to_numeric(df["TotalVolume"], errors="coerce"),
        "markets": df.get("Market", pd.Series("", index=df.index)).astype(str),
    })
    return out.dropna(subset=["short_volume", "finra_volume"]).reset_index(drop=True)


class ShortVolumeStore:
    """data/flow/short_volume/<YYYY-MM-DD>.parquet, one file per session. A file's
    existence means that day is done (resumable); days FINRA does not have are listed in
    _missing.json so they are not re-requested every night."""

    def __init__(self, data_dir: str):
        self.dir = os.path.join(data_dir, "flow", "short_volume")
        self.missing_path = os.path.join(self.dir, "_missing.json")

    def path(self, day: str) -> str:
        return os.path.join(self.dir, f"{day}.parquet")

    def days(self) -> list[str]:
        if not os.path.isdir(self.dir):
            return []
        return sorted(f[:-8] for f in os.listdir(self.dir)
                      if f.endswith(".parquet") and not f.startswith("."))

    def missing(self) -> dict[str, str]:
        if not os.path.exists(self.missing_path):
            return {}
        with open(self.missing_path) as f:
            return json.load(f)

    def mark_missing(self, day: str, reason: str) -> None:
        m = self.missing()
        m[day] = reason
        os.makedirs(self.dir, exist_ok=True)
        tmp = self.missing_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(m, f, indent=1, sort_keys=True)
        os.replace(tmp, self.missing_path)

    def write(self, day: str, df: pd.DataFrame) -> None:
        os.makedirs(self.dir, exist_ok=True)
        tmp = os.path.join(self.dir, f".{day}.tmp")
        df[SHORT_VOLUME_COLUMNS].to_parquet(tmp, index=False)
        os.replace(tmp, self.path(day))

    def todo(self, sessions: list[str], retry_missing_after: str | None = None) -> list[str]:
        """Sessions on/after REGSHO_FIRST_DAY not stored yet. A day marked missing is
        retried only when it is on/after `retry_missing_after` (a file can land late)."""
        have, miss = set(self.days()), self.missing()
        out = []
        for d in sessions:
            if d < REGSHO_FIRST_DAY or d in have:
                continue
            if d in miss and (retry_missing_after is None or d < retry_missing_after):
                continue
            out.append(d)
        return out

    def load(self, tickers=None, start: str | None = None) -> pd.DataFrame:
        days = [d for d in self.days() if start is None or d >= start]
        if not days:
            return pd.DataFrame(columns=SHORT_VOLUME_COLUMNS)
        import pyarrow.dataset as ds
        dset = ds.dataset([self.path(d) for d in days], format="parquet")
        flt = ds.field("ticker").isin(list(tickers)) if tickers is not None else None
        return dset.to_table(filter=flt).to_pandas()


def fetch_regsho_day(session, day: str, timeout: float = 60) -> pd.DataFrame | None:
    """The day's file, or None when FINRA has none (403/404 — holidays, pre-2018-08)."""
    r = session.get(regsho_url(day), timeout=timeout, headers=_HEADERS)
    if r.status_code in (403, 404):
        return None
    r.raise_for_status()
    return parse_regsho(r.text)


def backfill_short_volume(store: ShortVolumeStore, session, sessions: list[str],
                          pause: float = 0.25, retry_missing_after: str | None = None,
                          log=print) -> dict:
    todo = store.todo(sessions, retry_missing_after)
    done = missing = failed = 0
    for i, day in enumerate(todo):
        try:
            df = fetch_regsho_day(session, day)
        except Exception as e:                       # noqa: BLE001 — next run retries
            failed += 1
            log(f"short volume {day}: {e}")
            continue
        if df is None or df.empty:
            store.mark_missing(day, "no file")
            missing += 1
        else:
            store.write(day, df)
            done += 1
        if (i + 1) % 100 == 0:
            log(f"short volume: {i + 1}/{len(todo)} days")
        time.sleep(pause)
    return {"todo": len(todo), "stored": done, "missing": missing, "failed": failed}


# ---- short interest ----------------------------------------------------------------
def settlement_candidates(year: int, month: int, is_business_day) -> list[dt.date]:
    """The two settlement dates of a month: the 15th and the month's last day, each
    rolled back to the nearest business day."""
    def roll_back(d: dt.date) -> dt.date:
        while not is_business_day(d):
            d -= dt.timedelta(days=1)
        return d
    mid = roll_back(dt.date(year, month, 15))
    nxt = dt.date(year + (month == 12), month % 12 + 1, 1)
    end = roll_back(nxt - dt.timedelta(days=1))
    return [mid, end]


def weekday_business(d: dt.date) -> bool:
    return d.weekday() < 5


def available_from(settlement: str, sessions: list[str],
                   lag: int = PUBLICATION_LAG_SESSIONS) -> str | None:
    """The first session a settlement date's figures may be used on: `lag` sessions
    after it. None when the store has not reached it yet."""
    i = int(np.searchsorted(np.asarray(sessions), settlement, side="right"))
    j = i + lag - 1
    return sessions[j] if j < len(sessions) else None


def si_request(settlement: str, offset: int = 0, limit: int = SI_PAGE) -> dict:
    return {"limit": limit, "offset": offset, "fields": SI_FIELDS,
            "compareFilters": [{"compareType": "EQUAL", "fieldName": "settlementDate",
                                "fieldValue": settlement}]}


def _flag(s: pd.Series) -> pd.Series:
    return s.astype(object).where(s.notna(), "").astype(str).replace({"None": "", "nan": ""})


def parse_si(records: list[dict]) -> pd.DataFrame:
    """API records -> SHORT_INTEREST_COLUMNS minus available_from. OTC issues dropped
    (the store holds exchange-listed names only)."""
    if not records:
        return pd.DataFrame(columns=[c for c in SHORT_INTEREST_COLUMNS if c != "available_from"])
    df = pd.DataFrame(records)
    df = df[df["marketClassCode"].astype(str).str.upper() != "OTC"]
    return pd.DataFrame({
        "settlement_date": df["settlementDate"].astype(str),
        "ticker": df["symbolCode"].map(store_symbol),
        "short_interest": pd.to_numeric(df["currentShortPositionQuantity"], errors="coerce"),
        "prev_short_interest": pd.to_numeric(df["previousShortPositionQuantity"], errors="coerce"),
        "finra_avg_daily_volume": pd.to_numeric(df["averageDailyVolumeQuantity"], errors="coerce"),
        "finra_days_to_cover": pd.to_numeric(df["daysToCoverQuantity"], errors="coerce"),
        "market": df["marketClassCode"].astype(str),
        "split_flag": _flag(df["stockSplitFlag"]),
        "revision_flag": _flag(df["revisionFlag"]),
    }).reset_index(drop=True)


def fetch_si_date(session, settlement: str, timeout: float = 60) -> pd.DataFrame:
    """Every exchange-listed row for one settlement date (paged)."""
    frames, offset = [], 0
    while True:
        r = session.post(SI_URL, json=si_request(settlement, offset), timeout=timeout,
                         headers={**_HEADERS, "Accept": "application/json"})
        if r.status_code == 204:
            break
        r.raise_for_status()
        recs = r.json()
        frames.append(parse_si(recs))
        total = int(r.headers.get("record-total", len(recs)))
        offset += len(recs)
        if not recs or offset >= total:
            break
    return pd.concat(frames, ignore_index=True) if frames else parse_si([])


class ShortInterestStore:
    """data/flow/short_interest.parquet (small: rewritten whole on each update)."""

    def __init__(self, data_dir: str):
        self.path = os.path.join(data_dir, "flow", "short_interest.parquet")

    def load(self) -> pd.DataFrame:
        if not os.path.exists(self.path):
            return pd.DataFrame(columns=SHORT_INTEREST_COLUMNS)
        return pd.read_parquet(self.path)

    def settlements(self) -> set[str]:
        df = self.load()
        return set(df["settlement_date"].unique()) if not df.empty else set()

    def save(self, df: pd.DataFrame) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        df[SHORT_INTEREST_COLUMNS].sort_values(["settlement_date", "ticker"]) \
            .to_parquet(tmp, index=False)
        os.replace(tmp, self.path)


def update_short_interest(store: ShortInterestStore, session, sessions: list[str],
                          today: dt.date, pause: float = 0.5, log=print) -> dict:
    """Fetch every settlement date since SI_FIRST_SETTLEMENT not stored yet (the latest
    two are always re-fetched: FINRA revises recent figures). `available_from` is
    recomputed from the session list each time, so a date settled after the store's
    last session gets its availability once the sessions exist."""
    have = store.settlements()
    first = dt.date.fromisoformat(SI_FIRST_SETTLEMENT)
    cands = []
    y, m = first.year, first.month
    while (y, m) <= (today.year, today.month):
        for d in settlement_candidates(y, m, weekday_business):
            if first <= d <= today:
                cands.append(d.isoformat())
        y, m = (y + (m == 12), m % 12 + 1)
    recent = set(sorted(have)[-2:])
    todo = [d for d in cands if d not in have or d in recent]
    old = store.load()
    frames = [old[~old["settlement_date"].isin(todo)]] if not old.empty else []
    got = empty = 0
    for d in todo:
        df = fetch_si_date(session, d)
        time.sleep(pause)
        if df.empty:
            # a holiday settlement rolls back one more day; try it before giving up
            prev = (dt.date.fromisoformat(d) - dt.timedelta(days=1))
            while not weekday_business(prev):
                prev -= dt.timedelta(days=1)
            if prev.isoformat() not in have:
                df = fetch_si_date(session, prev.isoformat())
                time.sleep(pause)
        if df.empty:
            empty += 1
            continue
        frames.append(df)
        got += 1
    if not frames:
        return {"candidates": len(cands), "fetched": 0, "empty": empty, "rows": 0}
    allf = pd.concat(frames, ignore_index=True).drop_duplicates(["settlement_date", "ticker"], keep="last")
    allf["available_from"] = allf["settlement_date"].map(
        {s: available_from(s, sessions) for s in allf["settlement_date"].unique()})
    store.save(allf)
    log(f"short interest: {got} settlement dates fetched, {empty} empty, "
        f"{allf['settlement_date'].nunique()} stored, {len(allf):,} rows")
    return {"candidates": len(cands), "fetched": got, "empty": empty, "rows": len(allf)}

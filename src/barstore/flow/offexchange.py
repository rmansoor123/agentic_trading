"""FINRA weekly off-exchange volume per stock (spec docs/superpowers/specs/2026-12-19-flow-sources-design.md §2).

Two public weekly summaries from FINRA's OTC Transparency data (no key needed):
  * ATS_W_SMBL — shares traded in alternative trading systems ("dark pools"), per symbol;
  * OTC_W_SMBL — off-exchange shares traded OUTSIDE ATSs (mostly wholesalers internalising
    retail orders), per symbol.
A week's figures are used only from the session after FINRA first published them
(`initialPublishedDate`: about 2 weeks after the week for Tier 1, 4 for Tier 2); later
revisions keep that availability date.

Stored in data/flow/offexchange_weekly.parquet: week_start, ticker, kind (ats|otc), shares,
trades, published.
"""
from __future__ import annotations

import datetime as dt
import os
import time

import pandas as pd

from barstore.flow.finra import store_symbol

URL = "https://api.finra.org/data/group/otcMarket/name/weeklySummary"
KINDS = {"ats": "ATS_W_SMBL", "otc": "OTC_W_SMBL"}
FIRST_WEEK = {"ats": "2021-10-04", "otc": "2021-10-04"}   # the API keeps ~5 years
PAGE = 5000
COLUMNS = ["week_start", "ticker", "kind", "shares", "trades", "published"]
HEADERS = {"User-Agent": "Agentic_Trading research", "Accept": "application/json"}


def weeks(first: str, last: dt.date) -> list[str]:
    d = pd.Timestamp(first)
    d -= pd.Timedelta(days=d.weekday())
    return [w.strftime("%Y-%m-%d") for w in pd.date_range(d, pd.Timestamp(last), freq="W-MON")]


def request_body(week: str, kind: str, offset: int = 0) -> dict:
    return {"limit": PAGE, "offset": offset,
            "compareFilters": [
                {"compareType": "EQUAL", "fieldName": "summaryTypeCode", "fieldValue": KINDS[kind]},
                {"compareType": "EQUAL", "fieldName": "weekStartDate", "fieldValue": week}]}


def parse(records: list[dict], kind: str) -> pd.DataFrame:
    if not records:
        return pd.DataFrame(columns=COLUMNS)
    df = pd.DataFrame(records)
    df = df[df["issueSymbolIdentifier"].notna() & (df["issueSymbolIdentifier"] != "")]
    return pd.DataFrame({
        "week_start": df["weekStartDate"].astype(str),
        "ticker": df["issueSymbolIdentifier"].map(store_symbol),
        "kind": kind,
        "shares": pd.to_numeric(df["totalWeeklyShareQuantity"], errors="coerce"),
        "trades": pd.to_numeric(df["totalWeeklyTradeCount"], errors="coerce"),
        "published": df["initialPublishedDate"].astype(str),
    }).groupby(["week_start", "ticker", "kind"], as_index=False) \
      .agg(shares=("shares", "sum"), trades=("trades", "sum"), published=("published", "max"))[COLUMNS]


def fetch_week(session, week: str, kind: str, timeout: float = 90) -> pd.DataFrame:
    frames, offset = [], 0
    while True:
        for attempt in range(4):
            r = session.post(URL, json=request_body(week, kind, offset), headers=HEADERS,
                             timeout=timeout)
            if r.status_code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(10 * (attempt + 1))
                continue
            break
        if r.status_code == 204:
            break
        r.raise_for_status()
        recs = r.json()
        frames.append(parse(recs, kind))
        total = int(r.headers.get("record-total", len(recs)))
        offset += len(recs)
        if not recs or offset >= total:
            break
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLUMNS)


class OffExchangeStore:
    def __init__(self, data_dir: str):
        self.path = os.path.join(data_dir, "flow", "offexchange_weekly.parquet")

    def load(self) -> pd.DataFrame:
        return pd.read_parquet(self.path) if os.path.exists(self.path) else pd.DataFrame(columns=COLUMNS)

    def save(self, df: pd.DataFrame) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        df = df.drop_duplicates(["week_start", "ticker", "kind"], keep="last") \
            .sort_values(["week_start", "kind", "ticker"]).reset_index(drop=True)
        df.to_parquet(self.path + ".tmp", index=False)
        os.replace(self.path + ".tmp", self.path)


def update(store: OffExchangeStore, session, today: dt.date, refetch_recent: int = 6,
           pause: float = 0.3, log=print, save_every: int = 25) -> int:
    """Fetch every week not stored yet, plus the last `refetch_recent` weeks (Tier 2 and
    revisions arrive late). Resumable: saves every `save_every` weeks."""
    cur = store.load()
    have = set(zip(cur["week_start"], cur["kind"])) if not cur.empty else set()
    new, n = [cur], 0
    for kind in KINDS:
        all_weeks = weeks(FIRST_WEEK[kind], today - dt.timedelta(days=14))
        recent = set(all_weeks[-refetch_recent:])
        todo = [w for w in all_weeks if (w, kind) not in have or w in recent]
        for i, w in enumerate(todo, 1):
            df = fetch_week(session, w, kind)
            if not df.empty:
                new.append(df)
                n += 1
            if i % save_every == 0:
                store.save(pd.concat(new, ignore_index=True))
                log(f"{kind}: {i}/{len(todo)} weeks (through {w})")
            time.sleep(pause)
    if n:
        store.save(pd.concat(new, ignore_index=True))
    return n


# --- metrics (pre-registered 2026-12-19, flow-sources spec §4) -------------------------
METRICS = {"ats_share_change": 1, "retail_share_change": -1}
BASELINE_WEEKS, BASELINE_MIN = 12, 8


def weekly_shares(ox: pd.DataFrame, bars: pd.DataFrame) -> pd.DataFrame:
    """ticker, week_start, ats_share, otc_share, available: each kind's weekly shares over
    the stock's total (raw) volume that week, usable from the session after FINRA first
    published the week."""
    b = bars[["ticker", "date", "volume"]].copy()
    d = pd.to_datetime(b["date"])
    b["week_start"] = (d - pd.to_timedelta(d.dt.weekday, unit="D")).dt.strftime("%Y-%m-%d")
    vol = b.groupby(["ticker", "week_start"], as_index=False)["volume"].sum()
    w = ox.pivot_table(index=["ticker", "week_start"], columns="kind", values="shares",
                       aggfunc="sum").reset_index()
    pub = ox.groupby(["ticker", "week_start"], as_index=False)["published"].max()
    w = w.merge(pub, on=["ticker", "week_start"]).merge(vol, on=["ticker", "week_start"])
    w = w[w["volume"] > 0]
    for k in ("ats", "otc"):
        col = w[k] if k in w.columns else pd.Series(float("nan"), index=w.index)
        w[f"{k}_share"] = (col.astype("float64") / w["volume"].astype("float64")).clip(0, 1.5)
    w["available"] = (pd.to_datetime(w["published"]) + pd.offsets.BDay(1)).dt.strftime("%Y-%m-%d")
    return w[["ticker", "week_start", "ats_share", "otc_share", "available"]]


def weekly_metrics(w: pd.DataFrame) -> pd.DataFrame:
    """Each share minus its own mean over the previous 12 weeks (at least 8)."""
    w = w.sort_values(["ticker", "week_start"]).copy()
    for src, out in (("ats_share", "ats_share_change"), ("otc_share", "retail_share_change")):
        g = w.groupby("ticker")[src]
        base = g.transform(lambda s: s.shift(1).rolling(BASELINE_WEEKS, min_periods=BASELINE_MIN).mean())
        w[out] = w[src] - base
    return w


def attach(panel: pd.DataFrame, wm: pd.DataFrame) -> pd.DataFrame:
    """Latest published weekly metrics on each (ticker, date), by availability."""
    left = panel.assign(_d=pd.to_datetime(panel["date"])).sort_values("_d")
    right = wm[["ticker", "available", *METRICS]].dropna(subset=list(METRICS), how="all")
    right = right.assign(_d=pd.to_datetime(right["available"])).sort_values("_d") \
        .drop(columns="available").drop_duplicates(["ticker", "_d"], keep="last")
    out = pd.merge_asof(left, right, on="_d", by="ticker", direction="backward")
    return out.drop(columns="_d").sort_values(["ticker", "date"]).reset_index(drop=True)

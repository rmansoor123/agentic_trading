"""MarketService — daily ETF returns and what drove SPY (the /market page).

Precomputes, nightly, from stored bars and SPY holdings snapshots:

    data/market_map/spy_holdings.parquet   holdings snapshots (written weekly)
    data/market_map/etf_returns.parquet    date, ticker, ret
    data/market_map/index.parquet          date, spy_ret, est_ret, coverage
    data/market_map/sectors.parquet        date, sector, contrib
    data/market_map/stocks.parquet         date, ticker, weight, ret, contrib

and serves day / trend / heatmap views from those tables. The attribution math
lives in `barstore.market_map`.
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

from barstore import market_map as mm
from barstore import sessions
from barstore.config import load_config
from barstore.store.barstore import BarStore
from service import BadRequest

_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "config.yaml")
_BUFFER_DAYS = 10          # extra history so the first window day has a prior close
_TOP_N = 10
PERIODS = {"1D": 1, "5D": 5, "10D": 10, "1M": 21, "3M": 63, "6M": 126, "1Y": 252}      # sessions, as on the macro board


class MarketService:
    def __init__(self, data_dir: str, config: dict | None = None):
        self.data_dir = data_dir
        self.store = BarStore(data_dir)
        self.dir = os.path.join(data_dir, "market_map")
        if config is None:
            try:
                config = load_config(_CONFIG_PATH).market_map or {}
            except Exception:                        # noqa: BLE001 — empty page, not a crash
                config = {}
        self.cfg = config
        self._tables: dict[str, tuple[float, pd.DataFrame]] = {}

    # ---- paths / tables --------------------------------------------------------
    def _path(self, name: str) -> str:
        return os.path.join(self.dir, f"{name}.parquet")

    def _table(self, name: str) -> pd.DataFrame:
        """Cached read, reloaded when the nightly precompute rewrites the file."""
        p = self._path(name)
        if not os.path.exists(p):
            raise BadRequest("market map not computed yet — run scripts/precompute_market_map.py")
        mtime = os.path.getmtime(p)
        hit = self._tables.get(name)
        if hit is None or hit[0] != mtime:
            self._tables[name] = (mtime, pd.read_parquet(p))
        return self._tables[name][1]

    def _write(self, name: str, df: pd.DataFrame) -> None:
        os.makedirs(self.dir, exist_ok=True)
        df.to_parquet(self._path(name), index=False)
        self._tables.pop(name, None)

    def _groups(self) -> list[dict]:
        return [{"name": g["name"], "etfs": dict(g.get("etfs") or {})}
                for g in self.cfg.get("groups") or []]

    def _etf_labels(self) -> dict[str, tuple[str, str]]:
        return {t: (g["name"], label) for g in self._groups() for t, label in g["etfs"].items()}

    # ---- holdings snapshots ----------------------------------------------------
    def save_holdings(self, holdings: pd.DataFrame, snapshot_date: str) -> int:
        """Store one holdings snapshot; re-running on the same date replaces it."""
        snap = holdings.assign(snapshot_date=snapshot_date)
        p = self._path("spy_holdings")
        if os.path.exists(p):
            old = pd.read_parquet(p)
            snap = pd.concat([old[old["snapshot_date"] != snapshot_date], snap],
                             ignore_index=True)
        self._write("spy_holdings", snap)
        return int((snap["snapshot_date"] == snapshot_date).sum())

    def _snapshots(self, available: set[str]) -> tuple[dict, dict[str, float], pd.DataFrame]:
        p = self._path("spy_holdings")
        if not os.path.exists(p):
            return {}, {}, pd.DataFrame()
        allh = pd.read_parquet(p)
        aliases = self.cfg.get("holdings_aliases") or {}
        snaps, coverage, latest = {}, {}, pd.DataFrame()
        for d, h in allh.groupby("snapshot_date"):
            res, covered = mm.resolve_holdings(h.drop(columns="snapshot_date"), aliases, available)
            res = res.set_index("ticker")
            snaps[d] = (res["weight"], res["sector"].replace("", "Other"))
            coverage[d] = covered
            latest = res
        return snaps, coverage, latest

    # ---- precompute ------------------------------------------------------------
    def _session_dates(self) -> list[str]:
        cov = sessions.session_coverage(self.store._read_table("bars"))
        return sorted(cov[cov >= sessions.MIN_COVERAGE].index.tolist())

    def _closes(self, tickers: list[str], start: str, as_of: str,
                dates: list[str]) -> pd.DataFrame:
        cols = {}
        for t in tickers:
            h = self.store.history(t, start, as_of, as_of)
            if not h.empty:
                cols[t] = h.set_index("date")["close"].astype("float64")
        return pd.DataFrame(cols).reindex(dates)

    def precompute(self) -> dict:
        dates = self._session_dates()
        if not dates:
            raise BadRequest("store has no bars")
        as_of = dates[-1]
        months = int(self.cfg.get("history_months", 12))
        window_start = (pd.Timestamp(as_of) - pd.DateOffset(months=months)).strftime("%Y-%m-%d")
        in_window = [d for d in dates if d >= window_start]
        first = dates.index(in_window[0])
        load_dates = dates[max(0, first - _BUFFER_DAYS):]
        start = load_dates[0]

        available = set(self.store._ensure_bars_index())
        snaps, coverage, latest = self._snapshots(available)
        etfs = [t for t in self._etf_labels() if t in available]
        closes = self._closes(sorted(set(etfs) | set(latest.index)), start, as_of, load_dates)

        # ETF returns
        etf_ret = mm.daily_returns(closes[[t for t in etfs if t in closes.columns]])
        etf_long = (etf_ret.loc[etf_ret.index >= window_start]
                    .rename_axis("date").reset_index()
                    .melt(id_vars="date", var_name="ticker", value_name="ret")
                    .dropna(subset=["ret"]))
        self._write("etf_returns", etf_long)

        # benchmark (the store's total-return SPY)
        bench = self.store.benchmark(start, as_of, as_of=as_of)
        spy = (bench.set_index("date")["close"].astype("float64").reindex(load_dates)
               .pct_change(fill_method=None).iloc[1:])

        if not snaps:
            index = pd.DataFrame({"date": spy.index, "spy_ret": spy.values,
                                  "est_ret": float("nan"), "coverage": float("nan")})
            self._write("index", index[index["date"] >= window_start])
            self._write("sectors", pd.DataFrame(columns=["date", "sector", "contrib"]))
            self._write("stocks", pd.DataFrame(columns=["date", "ticker", "weight", "ret", "contrib"]))
            return {"as_of": as_of, "days": len(in_window), "etfs": len(etfs), "holdings": 0}

        held = closes[[t for t in latest.index if t in closes.columns]]
        att = mm.attribute_with_snapshots(held, snaps)
        keep = att.index_ret.index >= window_start
        snap_dates = sorted(snaps)
        cov_for = {d: coverage[max([s for s in snap_dates if s <= d], default=snap_dates[0])]
                   for d in att.index_ret.index[keep]}
        idx = att.index_ret[keep]
        self._write("index", pd.DataFrame({
            "date": idx.index, "spy_ret": spy.reindex(idx.index).values,
            "est_ret": idx.values, "coverage": [cov_for[d] for d in idx.index]}))

        sec = att.by_sector[keep].rename_axis("date").reset_index().melt(
            id_vars="date", var_name="sector", value_name="contrib")
        self._write("sectors", sec)

        stocks = pd.DataFrame({
            "weight": att.weights[keep].stack(),
            "ret": att.returns[keep].stack(),
            "contrib": att.by_stock[keep].stack(),
        }).rename_axis(["date", "ticker"]).reset_index()
        self._write("stocks", stocks[stocks["weight"] > 0])

        return {"as_of": as_of, "days": int(keep.sum()), "etfs": len(etfs),
                "holdings": len(latest), "coverage": round(coverage[snap_dates[-1]], 4)}

    # ---- views -----------------------------------------------------------------
    def dates(self) -> list[str]:
        return sorted(self._table("index")["date"].tolist())

    def _holding_info(self) -> pd.DataFrame:
        p = self._path("spy_holdings")
        if not os.path.exists(p):
            return pd.DataFrame(columns=["name", "sector"])
        h = pd.read_parquet(p)
        h = h[h["snapshot_date"] == h["snapshot_date"].max()]
        aliases = self.cfg.get("holdings_aliases") or {}
        h = h.assign(ticker=h["ticker"].map(lambda t: aliases.get(t, t)))
        return h.drop_duplicates("ticker").set_index("ticker")[["name", "sector"]]

    def day(self, date: str | None = None) -> dict:
        all_dates = self.dates()
        if not all_dates:
            raise BadRequest("market map is empty")
        date = date or all_dates[-1]
        if date not in all_dates:
            raise BadRequest(f"no market data for {date}")

        row = self._table("index").set_index("date").loc[date]
        sector_etf = self.cfg.get("sector_etfs") or {}
        etf = self._table("etf_returns")
        etf_day = etf[etf["date"] == date].set_index("ticker")["ret"]

        sec = self._table("sectors")
        sec = sec[sec["date"] == date].sort_values("contrib", ascending=False)
        sectors = [{"sector": r.sector, "etf": sector_etf.get(r.sector),
                    "contrib": float(r.contrib),
                    "etf_ret": _num(etf_day.get(sector_etf.get(r.sector)))}
                   for r in sec.itertuples()]

        stocks = self._table("stocks")
        stocks = stocks[stocks["date"] == date].sort_values("contrib", ascending=False)
        info = self._holding_info()

        def movers(df: pd.DataFrame) -> list[dict]:
            return [{"ticker": r.ticker,
                     "name": str(info["name"].get(r.ticker, "")) if r.ticker in info.index else "",
                     "sector": str(info["sector"].get(r.ticker, "")) if r.ticker in info.index else "",
                     "weight": float(r.weight), "ret": float(r.ret), "contrib": float(r.contrib)}
                    for r in df.itertuples()]

        labels = self._etf_labels()
        groups = [{"name": g["name"],
                   "etfs": [{"ticker": t, "label": label, "ret": _num(etf_day.get(t))}
                            for t, label in g["etfs"].items()]}
                  for g in self._groups()]

        est = _num(row["est_ret"])
        spy = _num(row["spy_ret"])
        return {
            "date": date, "dates": all_dates,
            "spy_ret": spy, "est_ret": est,
            "residual": None if spy is None or est is None else spy - est,
            "coverage": _num(row["coverage"]),
            "sectors": sectors,
            "leaders": movers(stocks.head(_TOP_N)),
            "laggards": movers(stocks.tail(_TOP_N).iloc[::-1]),
            "groups": groups,
            "etf_count": sum(1 for t in labels if t in etf_day.index),
        }

    def _period(self, period: str, dates: list[str]) -> tuple[str, str] | None:
        """(first, last) session of a named period, or None when the stored history does not cover it."""
        last = dates[-1]
        if period in PERIODS:
            n = PERIODS[period]
            return (dates[-n], last) if len(dates) >= n else None
        year = int(last[:4]) - (period == "LY")
        mine = [d for d in dates if d[:4] == str(year)]
        return (mine[0], mine[-1]) if mine and dates[0] < f"{year}-01-01" else None

    def window(self, period: str | None = None, start: str | None = None, end: str | None = None) -> dict:
        """What drove SPY over a period, in the shape of `day`. Each day's contribution counts on what a dollar in SPY had
        grown to by the evening before, so the parts add up to SPY's compounded return (and not to a plain sum of days)."""
        dates = self.dates()
        if not dates:
            raise BadRequest("market map is empty")
        spans = {p: s for p in (*PERIODS, "YTD", "LY") if (s := self._period(p, dates))}
        if period:
            if period not in spans:
                raise BadRequest(f"no history for {period}")
            start, end = spans[period]
        inside = [d for d in dates if (start or dates[0]) <= d <= (end or dates[-1])]
        if not inside:
            raise BadRequest("no trading day in that window")
        first, last = inside[0], inside[-1]

        def part(name: str) -> pd.DataFrame:
            t = self._table(name)
            return t[t["date"].between(first, last)]
        index = part("index").set_index("date").reindex(inside)
        spy = index["spy_ret"].fillna(0.0)
        grown = (1 + spy).cumprod()
        before = grown.shift(1).fillna(1.0)
        spy_ret, est = float(grown.iloc[-1] - 1), float((index["est_ret"] * before).sum(min_count=1))

        etf = part("etf_returns").pivot(index="date", columns="ticker", values="ret").reindex(inside)
        etf_ret = ((1 + etf).prod(min_count=1) - 1).where(etf.iloc[0].notna())     # opened inside the window: no return for it
        sector_etf = self.cfg.get("sector_etfs") or {}
        sec = part("sectors")
        sec = (sec["contrib"] * sec["date"].map(before)).groupby(sec["sector"]).sum().sort_values(ascending=False)
        st = part("stocks")
        st = st.assign(contrib=st["contrib"] * st["date"].map(before), grew=np.log1p(st["ret"]))
        st = st.groupby("ticker").agg(weight=("weight", "sum"), contrib=("contrib", "sum"), grew=("grew", "sum"), days=("date", "nunique")).sort_values("contrib", ascending=False)
        info = self._holding_info()

        def movers(x: pd.DataFrame) -> list[dict]:
            return [{"ticker": t, "name": str(info["name"].get(t, "")), "sector": str(info["sector"].get(t, "")), "weight": float(r.weight) / len(inside),
                     "ret": float(np.expm1(r.grew)), "contrib": float(r.contrib)} for t, r in zip(x.index, x.itertuples())]
        whole = st[st["days"] == len(inside)].sort_values("grew", ascending=False)      # priced all the way: no part-period returns
        up, down = st[st["contrib"] > 0], st[st["contrib"] < 0]
        return {"start": first, "date": last, "days": len(inside), "dates": dates, "periods": list(spans), "spy_ret": spy_ret, "est_ret": _num(est),
                "residual": None if pd.isna(est) else spy_ret - est, "coverage": _num(index["coverage"].mean()),
                "sectors": [{"sector": s, "etf": sector_etf.get(s), "contrib": float(v), "etf_ret": _num(etf_ret.get(sector_etf.get(s)))} for s, v in sec.items()],
                "leaders": movers(up.head(_TOP_N)), "laggards": movers(down.tail(_TOP_N).iloc[::-1]),
                "best": movers(whole.head(_TOP_N)), "worst": movers(whole.tail(_TOP_N).iloc[::-1]),
                "top_share": float(up["contrib"].head(_TOP_N).sum()), "up": len(up), "down": len(down),
                "groups": [{"name": g["name"], "etfs": [{"ticker": t, "label": label, "ret": _num(etf_ret.get(t))} for t, label in g["etfs"].items()]} for g in self._groups()],
                "etf_count": int(etf_ret.notna().sum())}

    def trend(self, months: int = 6) -> dict:
        if months < 1 or months > 24:
            raise BadRequest("months must be between 1 and 24")
        index = self._table("index").sort_values("date")
        if index.empty:
            raise BadRequest("market map is empty")
        cutoff = (pd.Timestamp(index["date"].iloc[-1]) - pd.DateOffset(months=months)).strftime("%Y-%m-%d")
        index = index[index["date"] > cutoff]
        sec = self._table("sectors")
        sec = sec[sec["date"] > cutoff].pivot(index="date", columns="sector", values="contrib") \
            .reindex(index["date"]).fillna(0.0)
        # biggest absolute movers first
        order = sec.sum().abs().sort_values(ascending=False).index.tolist()
        sec = sec[order]

        spy = index.set_index("date")["spy_ret"].fillna(0.0)
        cum_sec = sec.cumsum()
        cum_spy = (1 + spy).cumprod() - 1
        series = [{"date": d, "spy": float(cum_spy[d]),
                   **{s: float(cum_sec.at[d, s]) for s in order}} for d in sec.index]

        month = pd.Index(sec.index).str.slice(0, 7)
        monthly = []
        for m in sorted(set(month)):
            mask = month == m
            spy_m = float((1 + spy[mask]).prod() - 1)
            contrib = {s: float(sec.loc[mask, s].sum()) for s in order}
            monthly.append({"month": m, "spy_ret": spy_m, "sectors": contrib,
                            "other": spy_m - sum(contrib.values()),
                            "days": int(mask.sum())})

        totals = {s: float(sec[s].sum()) for s in order}
        return {"months": months, "start": sec.index[0] if len(sec) else None,
                "end": sec.index[-1] if len(sec) else None,
                "sectors": order, "sector_etfs": self.cfg.get("sector_etfs") or {},
                "series": series, "monthly": monthly, "totals": totals,
                "spy_total": float(cum_spy.iloc[-1]) if len(cum_spy) else None}

    def heatmap(self, days: int | None = None) -> dict:
        days = days or int(self.cfg.get("heatmap_days", 30))
        if days < 1 or days > 260:
            raise BadRequest("days must be between 1 and 260")
        etf = self._table("etf_returns")
        dates = sorted(etf["date"].unique())[-days:]
        wide = etf[etf["date"].isin(dates)].pivot(index="ticker", columns="date", values="ret") \
            .reindex(columns=dates)
        rows = []
        for g in self._groups():
            for t, label in g["etfs"].items():
                vals = wide.loc[t].tolist() if t in wide.index else [None] * len(dates)
                rows.append({"ticker": t, "label": label, "group": g["name"],
                             "rets": [_num(v) for v in vals]})
        return {"dates": dates, "rows": rows}


def _num(v) -> float | None:
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(f) else f

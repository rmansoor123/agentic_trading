"""MarketService — daily ETF returns and what drove SPY (the /market page).

Precomputes, nightly, from stored bars and SPY holdings snapshots:

    data/market_map/spy_holdings.parquet   holdings snapshots (written weekly)
    data/market_map/etf_returns.parquet    date, ticker, ret
    data/market_map/index.parquet          date, spy_ret, est_ret, coverage
    data/market_map/sectors.parquet        date, sector, contrib
    data/market_map/stocks.parquet         date, ticker, weight, ret, contrib

The other index funds (config `market_map.indexes`: Nasdaq 100, Russell 2000 ...) get the same four tables with the
fund's name in front, e.g. qqq_holdings.parquet and qqq_stocks.parquet.

It serves day / window / trend / ETF views from those tables. The attribution math
lives in `barstore.market_map`.
"""
from __future__ import annotations

import datetime as dt
import os

import numpy as np
import pandas as pd

from barstore import market_map as mm
from barstore.market_calendar import ET
from barstore import sessions
from barstore.config import load_config
from barstore.lab import fast_bars
from barstore.store.barstore import BarStore
from live_quotes import LiveQuotes, phase
from service import BadRequest

_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "config.yaml")
_BUFFER_DAYS = 10          # extra history so the first window day has a prior close
_TOP_N = 10
_TOP_PERF = 30          # best and worst performers
_MAX_GAP = 5            # sessions without a trade before a holding counts as unpriced
PERIODS = {"1D": 1, "5D": 5, "10D": 10, "1M": 21, "3M": 63, "6M": 126, "1Y": 252}      # sessions, as on the macro board
LASTING = {"1D": 1, "3D": 3, "5D": 5, "10D": 10, "3W": 15, "1M": 21, "2M": 42, "3M": 63, "6M": 126, "YTD": 0, "1Y": 252, "2Y": 504}      # windows of the drivers view

ETF_PERIODS = {"5D": 5, "10D": 10, "20D": 20, "30D": 30, "2M": 42, "3M": 63, "6M": 126, "1Y": 252, "2Y": 504}
DAILY_MAX = 30          # the page shows single days up to here, a summary beyond


class MarketService:
    def __init__(self, data_dir: str, config: dict | None = None, quotes: LiveQuotes | None = None):
        self.data_dir = data_dir
        self.quotes = quotes or LiveQuotes()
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

    def funds(self) -> dict[str, str]:
        """The index funds the page can explain, fund -> index name."""
        return dict(self.cfg.get("indexes") or {"SPY": "S&P 500"})

    def _name(self, table: str, fund: str) -> str:
        if fund not in self.funds():
            raise BadRequest(f"unknown index fund {fund}")
        return ("spy_holdings" if table == "holdings" else table) if fund == "SPY" else f"{fund.lower()}_{table}"

    def _groups(self) -> list[dict]:
        return [{"name": g["name"], "etfs": dict(g.get("etfs") or {})}
                for g in self.cfg.get("groups") or []]

    def _etf_labels(self) -> dict[str, tuple[str, str]]:
        return {t: (g["name"], label) for g in self._groups() for t, label in g["etfs"].items()}

    def _areas(self) -> list[dict]:
        """The ETF returns table's funds; the groups when no areas are configured."""
        return [{"name": g["name"], "etfs": dict(g.get("etfs") or {})} for g in self.cfg.get("areas") or self._groups()]

    def all_etfs(self) -> list[str]:
        return list(dict.fromkeys([*self._etf_labels(), *(t for g in self._areas() for t in g["etfs"])]))

    # ---- holdings snapshots ----------------------------------------------------
    def save_holdings(self, holdings: pd.DataFrame, snapshot_date: str, fund: str = "SPY") -> int:
        """Store one holdings snapshot; re-running on the same date replaces it."""
        snap = holdings.assign(snapshot_date=snapshot_date)
        p = self._path(self._name("holdings", fund))
        if os.path.exists(p):
            old = pd.read_parquet(p)
            snap = pd.concat([old[old["snapshot_date"] != snapshot_date], snap],
                             ignore_index=True)
        self._write(self._name("holdings", fund), snap)
        return int((snap["snapshot_date"] == snapshot_date).sum())

    def _snapshots(self, available: set[str], fund: str = "SPY") -> tuple[dict, dict[str, float], pd.DataFrame]:
        p = self._path(self._name("holdings", fund))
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

        available = set(self.store._ensure_bars_index())
        snaps = {f: self._snapshots(available, f) for f in self.funds()}
        etfs = [t for t in self.all_etfs() if t in available]
        names = {*etfs, *(f for f in snaps if f in available), *(t for _, _, latest in snaps.values() for t in latest.index)}
        closes = pd.DataFrame(index=load_dates)          # stays empty when the store has none of the funds or their stocks
        if names:
            w = fast_bars.tables(self.data_dir, names, load_dates[0], as_of, load_dates, true_dividends=True)
            ca = self.store._read_table("corporate_actions")
            closes = mm.clean_closes(w["open"], w["close"], w["volume"], ca[ca["type"].eq("split") & ca["ticker"].isin(names)], _MAX_GAP)

        # ETF returns
        etf_ret = mm.daily_returns(mm.drop_bad_prints(closes[[t for t in etfs if t in closes.columns]].astype("float64")))
        etf_long = (etf_ret.loc[etf_ret.index >= window_start]
                    .rename_axis("date").reset_index()
                    .melt(id_vars="date", var_name="ticker", value_name="ret")
                    .dropna(subset=["ret"]))
        self._write("etf_returns", etf_long)
        self._write("etf_compare", self._compare(etfs, dates))

        # the benchmark comes from the store (total-return SPY); the other funds from the same adjusted closes
        bench = self.store.benchmark(load_dates[0], as_of, as_of=as_of)
        spy = bench.set_index("date")["close"].astype("float64").reindex(load_dates)
        done = {}
        for fund, (snap, coverage, latest) in snaps.items():
            price = spy if fund == "SPY" else closes.get(fund)
            if price is None or (fund != "SPY" and not snap):       # no holdings saved yet: the page does not offer it
                continue
            self._attribute(fund, price.pct_change(fill_method=None).iloc[1:], closes, snap, coverage, latest, window_start)
            done[fund] = {"holdings": len(latest), "coverage": round(coverage[max(coverage)], 4) if coverage else 0.0}
        return {"as_of": as_of, "days": len(in_window), "etfs": len(etfs), **done.get("SPY", {"holdings": 0}), "funds": done}

    def _compare(self, etfs: list[str], dates: list[str]) -> pd.DataFrame:
        """The funds' returns from 6 months to 10 years, which reach further back than the daily table."""
        since = (pd.Timestamp(dates[-1]) - pd.DateOffset(years=10, days=15)).strftime("%Y-%m-%d")
        days = [d for d in dates if d >= since]
        if not etfs:
            return pd.DataFrame(columns=["ticker", *mm.COMPARE])
        w = fast_bars.tables(self.data_dir, etfs, days[0], days[-1], days, true_dividends=True)
        ca = self.store._read_table("corporate_actions")
        closes = mm.clean_closes(w["open"], w["close"], w["volume"], ca[ca["type"].eq("split") & ca["ticker"].isin(etfs)], _MAX_GAP)
        return mm.compare(mm.drop_bad_prints(closes.astype("float64")))

    def _attribute(self, fund: str, fund_ret: pd.Series, closes: pd.DataFrame, snaps: dict, coverage: dict[str, float],
                   latest: pd.DataFrame, window_start: str) -> None:
        def write(table: str, df: pd.DataFrame) -> None:
            self._write(self._name(table, fund), df)
        if not snaps:
            index = pd.DataFrame({"date": fund_ret.index, "spy_ret": fund_ret.values,
                                  "est_ret": float("nan"), "coverage": float("nan")})
            write("index", index[index["date"] >= window_start])
            write("sectors", pd.DataFrame(columns=["date", "sector", "contrib"]))
            write("stocks", pd.DataFrame(columns=["date", "ticker", "weight", "ret", "contrib"]))
            return

        held = closes[[t for t in latest.index if t in closes.columns]]
        att = mm.attribute_with_snapshots(held, snaps)
        keep = att.index_ret.index >= window_start
        snap_dates = sorted(snaps)
        cov_for = {d: coverage[max([s for s in snap_dates if s <= d], default=snap_dates[0])]
                   for d in att.index_ret.index[keep]}
        idx = att.index_ret[keep]
        write("index", pd.DataFrame({
            "date": idx.index, "spy_ret": fund_ret.reindex(idx.index).values,      # the fund's own return, whichever fund
            "est_ret": idx.values, "coverage": [cov_for[d] for d in idx.index]}))
        write("sectors", att.by_sector[keep].rename_axis("date").reset_index().melt(
            id_vars="date", var_name="sector", value_name="contrib"))
        stocks = pd.DataFrame({
            "weight": att.weights[keep].stack(),
            "ret": att.returns[keep].stack(),
            "contrib": att.by_stock[keep].stack(),
        }).rename_axis(["date", "ticker"]).reset_index()
        write("stocks", stocks[stocks["weight"] > 0])

    # ---- views -----------------------------------------------------------------
    def dates(self, fund: str = "SPY") -> list[str]:
        return sorted(self._table(self._name("index", fund))["date"].tolist())

    def _holding_info(self, fund: str = "SPY") -> pd.DataFrame:
        p = self._path(self._name("holdings", fund))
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

    def _first_snapshot(self, fund: str) -> str | None:
        p = self._path(self._name("holdings", fund))
        return str(self._table(self._name("holdings", fund))["snapshot_date"].min()) if os.path.exists(p) else None

    def window(self, period: str | None = None, start: str | None = None, end: str | None = None, fund: str = "SPY") -> dict:
        """What drove an index fund over a period, in the shape of `day`. Each day's contribution counts on what a dollar in the fund had
        grown to by the evening before, so the parts add up to its compounded return (and not to a plain sum of days)."""
        dates = self.dates(fund)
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
            t = self._table(name if name == "etf_returns" else self._name(name, fund))
            return t[t["date"].between(first, last)]
        return {**self._summary(fund, inside, part("index"), part("etf_returns"), part("sectors"), part("stocks")), "dates": dates, "periods": list(spans)}

    def live(self, fund: str = "SPY", now: dt.datetime | None = None) -> dict:
        """What is driving an index fund today, on real-time prices: `window` for a day that is not stored yet. Falls back to
        the last stored day (and says why) when that day is today's, on a day without trading, or when no quotes come."""
        now = now or dt.datetime.now(dt.timezone.utc)
        stored = self.window("1D", fund=fund)
        last, when = stored["date"], phase(now)

        def closing(why: str) -> dict:
            return {**stored, "live": {"on": False, "why": why, "phase": when}}
        etfs = set(self._etf_labels())
        try:
            q, at, end = self._quotes([f["fund"] for f in stored["funds"]])
        except RuntimeError as e:
            return closing(str(e))
        if fund not in q.index:
            return closing("Schwab has no live price for this fund")
        day = q.at[fund, "day"]
        if day <= last:
            return closing("The market is closed" if when in ("after", "closed") else "No trades yet today")

        if day < now.astimezone(ET).date().isoformat():      # an earlier day we have not stored: its session is over
            when = "after"
        # after the bell the regular session's last price counts, not the evening trades
        price = q["regular"].where(q["regular"] > 0, q["last"]) if when == "after" else q["last"]
        ret = (price / self._previous(q, last) - 1).where(q["day"] == day)           # not traded today: no move yet
        weight = _drifted(end[fund])
        mine = ret.reindex(weight.index)
        stocks = pd.DataFrame({"date": day, "ticker": weight.index, "weight": weight.to_numpy(), "ret": mine.fillna(0.0).to_numpy()})
        stocks["contrib"] = stocks["weight"] * stocks["ret"]
        sector = self._holding_info(fund)["sector"].reindex(weight.index).replace("", "Other").fillna("Other")
        sectors = stocks["contrib"].groupby(sector.to_numpy()).sum().rename_axis("sector").reset_index().assign(date=day)
        index = pd.DataFrame({"date": [day], "spy_ret": [ret.get(fund)], "est_ret": [stocks["contrib"].sum()], "coverage": [stored["coverage"]]})
        etf = ret.reindex(sorted(etfs)).dropna().rename_axis("ticker").reset_index(name="ret").assign(date=day)
        traded = set(mine.dropna().index)
        out = self._summary(fund, [day], index, etf, sectors, stocks, rank=traded)
        return {**out, "dates": stored["dates"], "periods": stored["periods"],
                "live": {"on": True, "phase": when, "read_at": dt.datetime.fromtimestamp(at, dt.timezone.utc).isoformat(), "traded": len(traded), "members": len(weight)}}

    def _quotes(self, funds: list[str]) -> tuple[pd.DataFrame, float, dict[str, pd.DataFrame]]:
        """Live quotes for everything the page can show (one shared request), when they were read, and each fund's last stored day."""
        end = {f: t[t["date"] == t["date"].max()].set_index("ticker") for f in funds for t in [self._table(self._name("stocks", f))]}
        q, at = self.quotes.get({*funds, *self._etf_labels(), *(t for s in end.values() for t in s.index)}, self.data_dir)
        return q, at, end

    def drivers(self, fund: str = "SPY", period: str | None = "1M", start: str | None = None, end: str | None = None, now: dt.datetime | None = None) -> dict:
        """Every stock of the fund over one window of LASTING, or between two dates: on how many days it rose and fell, its return, and the
        points it gave the fund (they compound, as in `window`). Largest gift first. `today`: its live move, not counted."""
        dates = self.dates(fund)
        if not dates:
            raise BadRequest("market map is empty")
        ytd = self._period("YTD", dates)
        spans = {w: n or (dates.index(ytd[1]) - dates.index(ytd[0]) + 1 if ytd else 0) for w, n in LASTING.items()}
        spans = {w: n for w, n in spans.items() if 0 < n <= len(dates)}
        if start or end:
            period, inside = None, [d for d in dates if (start or dates[0]) <= d <= (end or dates[-1])]
        elif period in spans:
            inside = dates[-spans[period]:]
        else:
            raise BadRequest(f"no history for {period}")
        if not inside:
            raise BadRequest("no trading day in that window")
        index = self._table(self._name("index", fund)).set_index("date")["spy_ret"].reindex(inside).fillna(0.0)
        before = (1 + index).cumprod().shift(1).fillna(1.0)
        st = self._table(self._name("stocks", fund))
        st = st[st["date"].between(inside[0], inside[-1])]
        g = st.assign(points=st["contrib"] * st["date"].map(before), grew=np.log1p(st["ret"]), up=st["ret"] > 0, down=st["ret"] < 0).groupby("ticker")
        d = g.agg(points=("points", "sum"), grew=("grew", "sum"), up=("up", "sum"), down=("down", "sum"), days=("ret", "count"), weight=("weight", "mean")).sort_values("points", ascending=False)
        info, (today, live) = self._holding_info(fund), self._today(fund, dates[-1], now or dt.datetime.now(dt.timezone.utc))
        rows = [{"ticker": r.Index, "name": str(info["name"].get(r.Index, "")), "sector": str(info["sector"].get(r.Index, "")), "weight": float(r.weight), "up": int(r.up), "down": int(r.down), "days": int(r.days),
                 "ret": float(np.expm1(r.grew)), "points": float(r.points), "today": _num(today.get(r.Index))} for r in d.itertuples()]
        ret = float((1 + index).prod() - 1)
        return {"fund": fund, "index": self.funds()[fund], "period": period, "periods": list(spans), "start": inside[0], "end": inside[-1], "oldest": dates[0], "newest": dates[-1], "days": len(inside),
                "ret": ret, "up_days": int((index > 0).sum()), "down_days": int((index < 0).sum()), "residual": ret - float(d["points"].sum()), "live": live, "rows": rows}

    def _today(self, fund: str, last: str, now: dt.datetime) -> tuple[dict[str, float], dict]:
        """Each member's live move since the last stored close, and the state of the live prices."""
        try:
            q, at, end = self._quotes([f for f in self.funds() if os.path.exists(self._path(self._name("stocks", f)))])
        except RuntimeError as e:
            return {}, {"on": False, "why": str(e)}
        day = q.at[fund, "day"] if fund in q.index else ""
        if day <= last:
            return {}, {"on": False}
        over = phase(now) == "after" or day < now.astimezone(ET).date().isoformat()
        price = q["regular"].where(q["regular"] > 0, q["last"]) if over else q["last"]
        ret = (price / self._previous(q, last) - 1).where(q["day"] == day)
        return ret.reindex(end[fund].index).dropna().to_dict(), {"on": True, "date": day, "read_at": dt.datetime.fromtimestamp(at, dt.timezone.utc).isoformat(), "fund": _num(ret.get(fund))}

    def _previous(self, q: pd.DataFrame, last: str) -> pd.Series:
        """Previous closes: Schwab's, which know about today's splits, unless it still shows the day before (seen in SPY's), then ours."""
        bars = pd.read_parquet(os.path.join(self.data_dir, "bars.parquet"), columns=["ticker", "close"], filters=[("date", "==", last), ("ticker", "in", list(q.index))])
        ours = bars.set_index("ticker")["close"].astype(float).reindex(q.index)
        fits = (q["prev"] / ours - 1).abs() < 0.001
        return q["prev"].where(q["prev"] > 0) if fits[ours.notna()].mean() > 0.5 else ours

    def _summary(self, fund: str, inside: list[str], index: pd.DataFrame, etf: pd.DataFrame, sec: pd.DataFrame, st: pd.DataFrame, rank: set | None = None) -> dict:
        """The page's numbers from daily tables of the sessions `inside`. `rank`: only these stocks can be best or worst."""
        index = index.set_index("date").reindex(inside)
        spy = index["spy_ret"].fillna(0.0)
        grown = (1 + spy).cumprod()
        before = grown.shift(1).fillna(1.0)
        spy_ret, est = float(grown.iloc[-1] - 1), float((index["est_ret"] * before).sum(min_count=1))

        etf = etf.pivot(index="date", columns="ticker", values="ret").reindex(inside)
        etf_ret = ((1 + etf).prod(min_count=1) - 1).where(etf.iloc[0].notna())     # opened inside the window: no return for it
        sector_etf = self.cfg.get("sector_etfs") or {}
        sec = (sec["contrib"] * sec["date"].map(before)).groupby(sec["sector"]).sum().sort_values(ascending=False)
        st = st.assign(contrib=st["contrib"] * st["date"].map(before), grew=np.log1p(st["ret"]))
        st = st.groupby("ticker").agg(weight=("weight", "sum"), contrib=("contrib", "sum"), grew=("grew", "sum"), days=("date", "nunique")).sort_values("contrib", ascending=False)
        info = self._holding_info(fund)

        def movers(x: pd.DataFrame) -> list[dict]:
            return [{"ticker": t, "name": str(info["name"].get(t, "")), "sector": str(info["sector"].get(t, "")), "weight": float(r.weight) / len(inside),
                     "ret": float(np.expm1(r.grew)), "contrib": float(r.contrib)} for t, r in zip(x.index, x.itertuples())]
        whole = st[st["days"] == len(inside)].sort_values("grew", ascending=False)      # priced all the way: no part-period returns
        whole = whole if rank is None else whole[whole.index.isin(rank)]
        n = min(_TOP_PERF, len(whole) // 2)             # 30 each way, never the same stock on both lists
        up, down = st[st["contrib"] > 0], st[st["contrib"] < 0]
        return {"start": inside[0], "date": inside[-1], "days": len(inside), "spy_ret": spy_ret, "est_ret": _num(est),
                "residual": None if pd.isna(est) else spy_ret - est, "coverage": _num(index["coverage"].mean()),
                "sectors": [{"sector": s, "etf": sector_etf.get(s), "contrib": float(v), "etf_ret": _num(etf_ret.get(sector_etf.get(s)))} for s, v in sec.items()],
                "leaders": movers(up.head(_TOP_N)), "laggards": movers(down.tail(_TOP_N).iloc[::-1]),
                "best": movers(whole.head(n)), "worst": movers(whole.tail(n).iloc[::-1]),
                "median_ret": _num(np.expm1(whole["grew"].median())), "weights_since": self._first_snapshot(fund),
                "fund": fund, "index": self.funds()[fund], "funds": [{"fund": f, "index": label} for f, label in self.funds().items() if os.path.exists(self._path(self._name("stocks", f)))],
                "top_share": float(up["contrib"].head(_TOP_N).sum()), "up": len(up), "down": len(down),
                "groups": [{"name": g["name"], "etfs": [{"ticker": t, "label": label, "ret": _num(etf_ret.get(t))} for t, label in g["etfs"].items()]} for g in self._groups()],
                "etf_count": int(etf_ret.notna().sum())}

    def trend(self, months: int = 6, fund: str = "SPY") -> dict:
        if months < 1 or months > 24:
            raise BadRequest("months must be between 1 and 24")
        index = self._table(self._name("index", fund)).sort_values("date")
        if index.empty:
            raise BadRequest("market map is empty")
        cutoff = (pd.Timestamp(index["date"].iloc[-1]) - pd.DateOffset(months=months)).strftime("%Y-%m-%d")
        index = index[index["date"] > cutoff]
        sec = self._table(self._name("sectors", fund))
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

    def etfs(self, period: str = "10D", start: str | None = None, end: str | None = None) -> dict:
        """Every ETF over the last sessions of ETF_PERIODS or between two dates: a summary, and the daily returns when there are DAILY_MAX days or fewer."""
        etf = self._table("etf_returns")
        dates = sorted(etf["date"].unique())
        if not dates:
            raise BadRequest("no ETF returns stored yet")
        spans = {**ETF_PERIODS, "YTD": sum(d[:4] == dates[-1][:4] for d in dates)}
        if start or end:
            period, inside = None, [d for d in dates if (start or dates[0]) <= d <= (end or dates[-1])]
        elif period in spans:
            inside = dates[-spans[period]:]
        else:
            raise BadRequest(f"no such period: {period}")
        if not inside:
            raise BadRequest("no trading day in that window")
        wide = etf[etf["date"].isin(inside)].pivot(index="date", columns="ticker", values="ret").reindex(inside)
        daily = len(inside) <= DAILY_MAX
        base = _etf_summary(wide["SPY"]) if "SPY" in wide else None
        far = self._table("etf_compare").set_index("ticker") if os.path.exists(self._path("etf_compare")) else pd.DataFrame(columns=mm.COMPARE)
        rows = []
        for g in self._areas():
            for t, label in g["etfs"].items():
                r = wide[t] if t in wide else pd.Series(np.nan, index=inside)
                x = _etf_summary(r)
                rows.append({"ticker": t, "label": label, "group": g["name"], "rets": [_num(v) for v in r] if daily else [],
                             "compare": {k: _num(far.at[t, k]) if t in far.index else None for k in mm.COMPARE}, "summary": x and {**x, "vs_spy": x["ret"] - base["ret"] if base else None}})
        return {"period": period, "days": len(inside), "daily": daily, "dates": inside if daily else [], "start": inside[0], "end": inside[-1], "oldest": dates[0], "newest": dates[-1], "rows": rows}


def _etf_summary(r: pd.Series) -> dict | None:
    """One fund's window in a few numbers; None when it did not trade from the first day. `fall`: the largest drop from a high to a later low.
    `from_high`: the last close against the window's highest close."""
    if r.empty or pd.isna(r.iloc[0]):
        return None
    r = r.fillna(0.0)
    level = np.concatenate([[1.0], (1 + r).cumprod().to_numpy()])
    top = np.maximum.accumulate(level)
    keep = np.unique(np.linspace(0, len(level) - 1, min(len(level), 60)).round().astype(int))
    return {"ret": float(level[-1] - 1), "month": float(level[-1] / level[-22] - 1) if len(level) >= 22 else None, "up": int((r > 0).sum()), "down": int((r < 0).sum()),
            "fall": float((level / top - 1).min()), "from_high": float(level[-1] / top[-1] - 1), "line": [round(float(v), 4) for v in level[keep]]}


def _drifted(day: pd.DataFrame) -> pd.Series:
    """A close's weights, from the weights before that session and its returns."""
    w = day["weight"] * (1 + day["ret"])
    return w / w.sum()


def _num(v) -> float | None:
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(f) else f

"""MarketService — daily ETF returns and what drove SPY (the /market page).

Precomputes, nightly, from stored bars and SPY holdings snapshots:

    data/market_map/spy_holdings.parquet   holdings snapshots (written weekly)
    data/market_map/etf_returns.parquet    date, ticker, ret
    data/market_map/index.parquet          date, spy_ret, est_ret, coverage
    data/market_map/sectors.parquet        date, sector, contrib
    data/market_map/stocks.parquet         date, ticker, weight, ret, contrib

The other index funds (config `market_map.indexes`: Nasdaq 100, Russell 2000 ...) get the same four tables with the
fund's name in front, e.g. qqq_holdings.parquet and qqq_stocks.parquet.

It serves day / window / trend / heatmap views from those tables. The attribution math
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
LASTING = {"1D": 1, "3D": 3, "5D": 5, "10D": 10, "3W": 15, "1M": 21, "2M": 42, "3M": 63, "6M": 126, "YTD": 0, "1Y": 252, "2Y": 504}      # windows of "what keeps moving it"
STEADY, MIN_POINTS = 0.55, 0.0001          # the same way in 55% of the bars, and at least 0.01 points in all
KEEP_ROWS = {"industries": 6, "stocks": 10}
SHARES = {"GOOG": "GOOGL", "FOX": "FOXA", "NWS": "NWSA"}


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
        etfs = [t for t in self._etf_labels() if t in available]
        names = {*etfs, *(f for f in snaps if f in available), *(t for _, _, latest in snaps.values() for t in latest.index)}
        closes = pd.DataFrame(index=load_dates)          # stays empty when the store has none of the funds or their stocks
        if names:
            w = fast_bars.tables(self.data_dir, names, load_dates[0], as_of, load_dates, true_dividends=True)
            ca = self.store._read_table("corporate_actions")
            closes = mm.clean_closes(w["open"], w["close"], w["volume"], ca[ca["type"].eq("split") & ca["ticker"].isin(names)], _MAX_GAP)

        # ETF returns
        etf_ret = mm.daily_returns(closes[[t for t in etfs if t in closes.columns]])
        etf_long = (etf_ret.loc[etf_ret.index >= window_start]
                    .rename_axis("date").reset_index()
                    .melt(id_vars="date", var_name="ticker", value_name="ret")
                    .dropna(subset=["ret"]))
        self._write("etf_returns", etf_long)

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
            return pd.DataFrame(columns=["name", "sector", "industry"])
        h = pd.read_parquet(p)
        h = h[h["snapshot_date"] == h["snapshot_date"].max()]
        aliases = self.cfg.get("holdings_aliases") or {}
        h = h.assign(ticker=h["ticker"].map(lambda t: aliases.get(t, t)))
        return h.reindex(columns=["ticker", "name", "sector", "industry"]).drop_duplicates("ticker").set_index("ticker")[["name", "sector", "industry"]]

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

    def keeps(self, fund: str = "SPY", period: str = "1M", now: dt.datetime | None = None) -> dict:
        """What has kept moving the fund the same way over one window of LASTING: industries and stocks that lifted or dragged it in
        most of its days (weeks, months for the long ones), and the big ones that did not do so steadily."""
        dates = self.dates(fund)
        if not dates:
            raise BadRequest("market map is empty")
        ytd = self._period("YTD", dates)
        spans = {w: n or (dates.index(ytd[1]) - dates.index(ytd[0]) + 1 if ytd else 0) for w, n in LASTING.items()}
        spans = {w: n for w, n in spans.items() if 0 < n <= len(dates)}
        if period not in spans:
            raise BadRequest(f"no history for {period}")
        st = self._table(self._name("stocks", fund))
        index = self._table(self._name("index", fund)).set_index("date")["spy_ret"].reindex(dates).fillna(0.0)
        points, rets = (st.pivot(index="date", columns="ticker", values=k).reindex(dates) for k in ("contrib", "ret"))
        info = self._holding_info(fund)
        for other, main in SHARES.items():           # two share classes are one company
            if {other, main} <= set(points.columns):
                points[main] = points[main].add(points.pop(other), fill_value=0.0)
        industry = info["industry"].reindex(points.columns).replace("", "Other").fillna("Other")
        tables = {"stocks": points, "industries": points.T.groupby(industry.to_numpy()).sum(min_count=1).T.drop(columns="Other", errors="ignore")}
        day, live = pd.DataFrame(columns=["weight", "ret"]), {"on": False}
        try:
            when = now or dt.datetime.now(dt.timezone.utc)
            q, at, end = self._quotes([f for f in self.funds() if os.path.exists(self._path(self._name("stocks", f)))])
            latest = q.at[fund, "day"] if fund in q.index else ""
            if latest > dates[-1]:
                over = phase(when) == "after" or latest < when.astimezone(ET).date().isoformat()
                price = q["regular"].where(q["regular"] > 0, q["last"]) if over else q["last"]
                ret = (price / self._previous(q, dates[-1]) - 1).where(q["day"] == latest)
                w = _drifted(end[fund])
                day = pd.DataFrame({"weight": w, "ret": ret.reindex(w.index)}).dropna()
                live = {"on": True, "date": latest, "read_at": dt.datetime.fromtimestamp(at, dt.timezone.utc).isoformat(), "fund": _num(ret.get(fund))}
        except RuntimeError as e:
            live = {"on": False, "why": str(e)}
        moved = (day["ret"] * day["weight"]).groupby(info["industry"].reindex(day.index)).sum() / day["weight"].groupby(info["industry"].reindex(day.index)).sum()
        today = {"stocks": day["ret"], "industries": moved}
        n = spans[period]
        own = np.expm1(np.log1p(rets.tail(n)).sum(min_count=n))
        out = {}
        for kind, part in tables.items():
            by = {w: steady(part, index, k) for w, k in spans.items()}
            d, bar = by[period]
            top = {}

            def row(t, r, part=part, kind=kind, by=by, bar=bar):
                more = {"name": str(info["name"].get(t, "")), "ret": _num(own.get(t))} if kind == "stocks" else {
                    "names": (points.loc[:, (industry == t).to_numpy()].tail(n).sum() * np.sign(r.points)).nlargest(3).index.tolist()}
                return {"key": t, "points": float(r.points), "hits": int(r.hits), "bars": int(r.bars), "strip": [_num(v) for v in bar[t]], "today": _num(today[kind].get(t)),
                        "also": [w for w in spans if w not in (period, "1D") and by[w][0].at[t, "side"] == np.sign(r.points)], **more}
            for name, side in (("up", 1), ("down", -1)):
                x = d[d["side"] == side]
                x = x.reindex(x["points"].abs().sort_values(ascending=False).index)
                top[name] = [row(r.Index, r) for r in x.head(KEEP_ROWS[kind]).itertuples()]
                top[f"{name}_total"], top[f"{name}_count"] = float(x["points"].sum()), len(x)
            x = d[(d["side"] == 0) & d["points"].notna()]
            x = x.reindex(x["points"].abs().sort_values(ascending=False).index).head(4)
            top["jumpy"] = [{"key": r.Index, "points": float(r.points), "hits": int(r.hits), "bars": int(r.bars)} for r in x.itertuples()]
            out[kind] = top
        size = blocks(n)
        inside = index.tail(n)
        return {"fund": fund, "index": self.funds()[fund], "period": period, "periods": list(spans), "start": dates[-n], "as_of": dates[-1], "days": n, "unit": {1: "day", 5: "week", 21: "month"}[size],
                "ret": float((1 + inside).prod() - 1), "up_days": int((inside > 0).sum()), "live": live, **out}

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


def _drifted(day: pd.DataFrame) -> pd.Series:
    """A close's weights, from the weights before that session and its returns."""
    w = day["weight"] * (1 + day["ret"])
    return w / w.sum()


def blocks(n: int) -> int:
    """Sessions to a bar: days up to 3 months, weeks up to a year, then months."""
    return 1 if n <= 63 else 5 if n <= 252 else 21


def steady(part: pd.DataFrame, index: pd.Series, n: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Over the last `n` sessions, for each column of `part` (dates x names, points for the fund): side (1 or -1 when it went the way of its
    total in at least STEADY of the bars, else 0), points, hits and bars; and the bars themselves. Points count on what the fund had grown to."""
    grown = (1 + index.tail(n)).cumprod()
    p = part.tail(n).mul(grown.shift(1).fillna(1.0), axis=0)
    size = blocks(n)
    bar = p.groupby((np.arange(len(p)) - len(p)) // size).sum(min_count=1)          # counted back from the last session
    points = bar.sum(min_count=1)
    seen = bar.notna().sum()
    hits = (bar.mul(np.sign(points), axis=1) > 0).sum()
    side = np.sign(points).where((hits >= STEADY * seen) & (points.abs() >= MIN_POINTS) & (seen == len(bar)), 0.0).fillna(0.0)
    return pd.DataFrame({"side": side.astype(int), "points": points, "hits": hits, "bars": seen}), bar


def _num(v) -> float | None:
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(f) else f

"""Today's move for the pages that are built before the open: Global macro, Industry view, Trending, News movers, Running now, Morning brief.

The pages keep their stored figures; this adds one number a row, asked for only while someone looks. Stocks, funds, volatility, US yields and
most currencies come from Schwab in real time. World indexes, coins and four currencies come from EODHD, 15-20 minutes late, at most every
`WORLD_KEEP` seconds (one call each). Default insurance and bond spreads are published once a day and have no figure for today. Nothing is stored."""
from __future__ import annotations

import datetime as dt
import json
import os
import threading
import time

import pandas as pd
import requests

from barstore import trending
from barstore.macro import board as K, industry as I, view as V, world as G
from barstore.market_calendar import ET
from barstore.redact import hide_tokens
from live_quotes import LiveQuotes, phase
from service import BadRequest

VOLATILITY = {"VIX.INDX": "$VIX", "VVIX.INDX": "$VVIX", "MOVE.INDX": "$MOVE"}
YIELDS = {"US5Y.GBOND": "$FVX", "US10Y.GBOND": "$TNX", "US30Y.GBOND": "$TYX"}              # quoted as ten times the yield
GAPS = [a for a, v in K.ASSETS.items() if v[1] == "gap"]
OIL = {"WTI": "-CL", "BRENT": "-BZ"}                                                       # futures; LiveQuotes writes / as -
DOLLAR = {"EURUSD": -0.576, "USDJPY": 0.136, "GBPUSD": -0.119, "USDCAD": 0.091, "USDSEK": 0.042, "USDCHF": 0.036}      # ICE dollar index weights
AT_EODHD = ("USDINR", "USDKRW", "USDTWD", "USDBRL")                                        # Schwab has no price for these
COINS = ("BTC-USD.CC", "ETH-USD.CC")
WORLD = [a for a, v in K.ASSETS.items() if v[3] == "World stocks"]
WORLD_KEEP = 600
MIN_MEMBERS = 3
PAGES = ("macro", "industries", "trending", "movers", "running", "morning")


def _fx(pair: str) -> str:
    return f"{pair[:3]}-{pair[3:]}"


def _after(close: float, move: float, unit: str) -> float:
    return close * (1 + move) if unit == "pct" else close + move / (100 if unit == "bp" else 1)


def last_close(row: dict, day: str) -> float:
    """The close before `day`. A row built this morning on a price of `day` itself holds it one 1D move back."""
    m = row["moves"].get("1D")
    if row["date"] < day or m is None:
        return row["level"]
    return row["level"] / (1 + m) if row["unit"] == "pct" else row["level"] - m / (100 if row["unit"] == "bp" else 1)


class Today:
    def __init__(self, data_dir: str, etfs=lambda: [], quotes: LiveQuotes | None = None, get=requests.get, clock=time.time):
        self.data_dir, self.etfs, self.get, self.clock = data_dir, etfs, get, clock
        self.stocks, self.markets = quotes or LiveQuotes(), quotes or LiveQuotes()          # two, so that one page's names do not push out the other's
        self._files: dict[str, tuple[float, dict]] = {}
        self._uni: tuple = (None, None)
        self._world: tuple[float, dict] = (-1e9, {})
        self._lock = threading.Lock()

    def _json(self, name: str) -> dict:
        path = os.path.join(self.data_dir, name)
        if not os.path.exists(path):
            return {}
        at = os.path.getmtime(path)
        if self._files.get(name, (None,))[0] != at:
            with open(path) as f:
                self._files[name] = (at, json.load(f))
        return self._files[name][1]

    def _universe(self, last: str) -> pd.DataFrame:
        key = (last, os.path.getmtime(os.path.join(self.data_dir, "bars.parquet")))
        if self._uni[0] != key:
            self._uni = (key, trending.universe(self.data_dir, last))
        return self._uni[1]

    def page(self, name: str, now: dt.datetime | None = None) -> dict:
        """{on, date, read_at, values: {row id: {move, at}}}. `move` is in the row's own unit; `on` is False, with a reason, when there is none."""
        now = now or dt.datetime.now(dt.timezone.utc)
        if name not in PAGES:
            raise BadRequest(f"no such page: {name}")
        m = self._json("morning.json")
        rows = {"trending": lambda: (m.get("trending") or {}), "movers": lambda: self._json("movers.json"), "running": lambda: self._json("running.json"),
                "morning": lambda: (m.get("movers") or {}), "industries": lambda: (m.get("industries") or {}), "macro": lambda: (m.get("board") or {})}[name]()
        last = rows.get("last_session") or rows.get("as_of")
        if not last:
            return {"on": False, "why": "This page has not been built yet", "values": {}}
        members: dict[str, list[str]] = {}
        if name == "macro":
            names = {*K.FUNDS, *V.TICKERS, *(c[2] for c in G.COUNTRIES if c[2]), *self.etfs()}
        elif name == "industries":
            uni = self._universe(last)
            members = {str(i): list(g.index) for i, g in uni[uni["industry"].fillna("").str.strip().ne("")].groupby("industry")}
            names = {*I.FUNDS.values(), *(t for g in members.values() for t in g), *(s["ticker"] for r in rows["industries"] for s in r["best"] + r["worst"])}
        elif name == "running":
            names = {s["ticker"] for g in rows["themes"] for s in g["stocks"]}
        else:
            names = {r["ticker"] for k in ("rows", "moves", "up", "down") for r in rows.get(k, [])}
        other = {*VOLATILITY.values(), *YIELDS.values(), *OIL.values(), *(_fx(p[0]) for p in G.PAIRS if p[0] not in AT_EODHD), *(_fx(p) for p in DOLLAR)} if name == "macro" else set()
        try:
            q, at = (self.markets if name == "macro" else self.stocks).get({*names, *other, "SPY"}, self.data_dir)
        except RuntimeError as e:
            return {"on": False, "why": str(e), "values": {}}
        day = q.at["SPY", "day"] if "SPY" in q.index else ""
        if day <= last:
            return {"on": False, "why": f"No trading since the {last} close shown here", "values": {}}
        over = phase(now) == "after" or day < now.astimezone(ET).date().isoformat()
        ret = self._returns(q.reindex([n for n in names if n in q.index]), last, day, over)
        price = q["regular"].where(q["regular"] > 0, q["last"]) if over else q["last"]
        values = {t: {"move": float(v), "at": float(q.at[t, "at"]), "price": float(price[t])} for t, v in ret.items()}
        if name == "macro":
            values |= self._others(q, day, rows)
        elif name == "industries":
            values |= {s: values[f] for s, f in I.FUNDS.items() if f in values}
            for g, ts in members.items():
                r = ret.reindex(ts).dropna()
                if len(r) >= MIN_MEMBERS:
                    values[f"industry:{g}"] = {"move": float(r.clip(-0.5, 1.0).mean()), "at": at}
        return {"on": True, "date": day, "is_today": day == now.astimezone(ET).date().isoformat(), "read_at": dt.datetime.fromtimestamp(at, dt.timezone.utc).isoformat(), "values": values}

    def _returns(self, q: pd.DataFrame, last: str, day: str, over: bool) -> pd.Series:
        """Moves since the `last` close: against Schwab's previous close, which knows about today's splits, unless it is another day's."""
        bars = pd.read_parquet(os.path.join(self.data_dir, "bars.parquet"), columns=["ticker", "close"], filters=[("date", "==", last), ("ticker", "in", list(q.index))])
        ours = bars.drop_duplicates("ticker").set_index("ticker")["close"].astype(float).reindex(q.index)
        same = ((q["prev"] / ours - 1).abs() < 0.001)[ours.notna()]
        before = q["prev"].where(q["prev"] > 0) if len(same) and same.mean() > 0.5 else ours
        price = q["regular"].where(q["regular"] > 0, q["last"]) if over else q["last"]
        return (price / before - 1).where((q["day"] == day) & (price > 0)).dropna()

    def _others(self, q: pd.DataFrame, day: str, board: dict) -> dict:
        def quote(symbol):
            if symbol not in q.index:
                return None
            r = q.loc[symbol]
            return r if r["day"] >= day and r["last"] > 0 and r["prev"] > 0 else None
        out: dict[str, dict] = {}
        for a, s in VOLATILITY.items():
            if (r := quote(s)) is not None:
                out[a] = {"move": float(r["last"] - r["prev"]), "at": float(r["at"]), "price": float(r["last"])}
        for a, s in YIELDS.items():
            if (r := quote(s)) is not None:
                out[a] = {"move": float((r["last"] - r["prev"]) * 10), "at": float(r["at"])}                 # basis points
        fx = {p: r for p in {*DOLLAR, *(x[0] for x in G.PAIRS)} if (r := quote(_fx(p))) is not None}
        out |= {p: {"move": float(r["last"] / r["prev"] - 1), "at": float(r["at"]), "price": float(r["last"])} for p, r in fx.items()}
        if all(p in out for p in DOLLAR):
            grown = 1.0
            for p, w in DOLLAR.items():
                grown *= (1 + out[p]["move"]) ** w
            out["DXY.INDX"] = {"move": grown - 1, "at": min(out[p]["at"] for p in DOLLAR)}
        for k, root in OIL.items():
            s = next((x for x in q.index if x.startswith(root) and len(x) <= len(root) + 3), None)          # Schwab answers with the contract's name
            if s and (r := quote(s)) is not None:
                out[k] = {"move": float(r["last"] / r["prev"] - 1), "at": float(r["at"]), "price": float(r["last"])}
        out |= {k: v for k, v in self._abroad().items() if k in COINS or dt.datetime.fromtimestamp(v["at"], dt.timezone.utc).date().isoformat() >= day}
        for g in board.get("groups", []):                # no live source, but this morning's figure was already today's
            for r in g["rows"]:
                if r["id"] not in out and r["id"] not in K.FUNDS and r["date"] == day and r["moves"].get("1D") is not None:
                    out[r["id"]] = {"move": r["moves"]["1D"], "at": dt.datetime.fromisoformat(board["generated_at"]).timestamp()}
        for g in GAPS:                                   # from the two yields as shown, so that the rows add up
            a, b = g.split("-")
            out.pop(g, None)
            if a in out and b in out:
                out[g] = {"move": out[a]["move"] - out[b]["move"], "at": min(out[a]["at"], out[b]["at"])}
        for g in board.get("groups", []):                # yields, gaps and the dollar index have a live move but no live price from the board's own source
            for r in g["rows"]:
                v = out.get(r["id"])
                if v and "price" not in v:
                    v["price"] = _after(last_close(r, day), v["move"], r["unit"])
        return out

    def _abroad(self) -> dict:
        """World indexes, coins and the currencies Schwab lacks. An answer, good or bad, is kept: the page never asks twice in ten minutes."""
        with self._lock:
            if self.clock() - self._world[0] < WORLD_KEEP:
                return self._world[1]
            ids = {a: a for a in (*WORLD, *COINS)} | {f"{p}.FOREX": p for p in AT_EODHD}
            token, out = os.environ.get("EODHD_API_TOKEN"), {}
            if token:
                first, *rest = ids
                try:
                    with hide_tokens():
                        r = self.get(f"https://eodhd.com/api/real-time/{first}", params={"api_token": token, "fmt": "json", "s": ",".join(rest)}, timeout=15)
                        r.raise_for_status()
                    for x in r.json():
                        try:
                            if x["code"] in ids and float(x["previousClose"]) > 0:
                                out[ids[x["code"]]] = {"move": float(x["close"]) / float(x["previousClose"]) - 1, "at": float(x["timestamp"]), "price": float(x["close"])}
                        except (KeyError, TypeError, ValueError):       # "NA": this market has no price now
                            continue
                except (requests.RequestException, ValueError):
                    pass                                                # these rows stay on this morning's figure
            self._world = (self.clock(), out)
            return out

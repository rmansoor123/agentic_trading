"""The book of the simulated accounts. It is only ever added to: one evening, one set of files, chained by fingerprints.
  entries/DAY.parquet    what happened, in order: start · decided · passed over · filled · not filled · half sold · sold · borrowing · unresolved · resolved · corrected
  holdings/DAY.parquet   what is held after the close, and what it is worth
  equity/DAY.parquet     cash, positions, gains, costs and equity of every session since the evening before
  candidates/DAY.parquet every opportunity the account could have bought that evening, its rank on the board, its place in the account's own order, and what was done with it and why (from rule version 2 on)
  evenings.jsonl         one line an evening with the fingerprints of its files and of the line before. Only what it speaks of was written (trade/commit.py)
Cash and holdings are added up from the entries, never worked out again from opportunities: a position is followed until it ends, however old the opportunity is.
Time: at a close the number of shares is decided and written down. At the next open they are bought, or fewer if the limits no longer allow as many at the real price. Exits follow trade/follow.py from the fill as it was written.
Value: shares x the price on the ticket at the fill x the change of the adjusted price since, so splits and dividends need no entry of their own. No trade today: the last close, marked stale. No trusted price: the value stands still, marked unresolved; never a gain or a loss.
A later price file changes no entry. What it would have changed is a correction of its own on the evening it is found. A result that becomes doubtful gives back a gain and keeps a loss. Nothing here can reach a broker."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from barstore.lab import execution as X
from barstore.trade import commit as C, follow as F, paper as PT, portfolio as PF, rules as R

VERSION, EACH, LOOK_BACK = 2, .02, 40                                                       # of this book's rules; share of equity a position; sessions after an exit in which a changed price file is still compared
ACCOUNTS = {                                                                               # name -> (side, classes of evidence it may buy, words)
    "buy": ("buy", ("paper", "validated"), "Buys whose past cases made money after costs in both periods"),
    "buy all": ("buy", ("paper", "validated", "research"), "Every buy candidate, to see whether the classes help"),
    "short": ("short", ("paper", "validated", "research"), "Short candidates, a research track of its own"),
}
SIDE = {"buy": 1, "short": -1}
TABLES = ("entries", "holdings", "equity", "candidates")
CHOICE = ["account", "place", "id", "ticker", "side", "kind", "h", "class", "ready", "usable", "order", "rank", "of", "what", "note", "version", "known_on"]
# session: when it happened; booked: the session in which this book took it in (later when it was only known later)
ENTRY = ["account", "what", "session", "booked", "id", "ticker", "side", "plan", "shares", "price", "cash", "gain", "fee", "note", "late", "version", "known_on"]
FACTS = ["id", "ticker", "side", "h", "first", "main", "class", "order", "sector", "dollars", "vol_21", "si", "sd"]


@dataclass
class Holding:
    id: str
    shares: int
    basis: float                                                                           # the price paid, as on the ticket that day
    at: str                                                                                # session of the fill
    decided: str
    limit: bool                                                                            # filled during the day
    half: int = 0                                                                          # shares of it already sold
    gain: float = 0.0                                                                      # of a part already sold
    kind: str = "open"


def _read(home, n) -> pd.DataFrame:
    x = C.read(Path(home), n)
    return pd.DataFrame(columns={"entries": ENTRY, "candidates": CHOICE}.get(n)) if x is None else x


entries, holdings, equity, candidates = (lambda home, n=n: _read(home, n) for n in TABLES)


def log(home) -> list[dict]:
    return C.log(Path(home))


def faults(home) -> list[str]:
    """Everything that does not add up, in words: the files and the log, and then the money, evening by evening, worked out again from the entries alone."""
    home = Path(home)
    out = C.faults(home, TABLES)
    if any(not x.startswith("left behind") for x in out):
        return out
    e, h, q = entries(home), holdings(home), equity(home)
    lines, own = ({k: g for k, g in x.groupby(["account", "known_on"])} if len(x) else {} for x in (q, h))
    for a in e["account"].unique():
        mine, b = {k: g.to_dict("records") for k, g in e[e["account"] == a].groupby("known_on")}, Book(a, e.iloc[:0], {}, None, None, "", PF.Limits())
        for day in [x["as_of"] for x in log(home)]:
            try:
                for r in mine.get(day, []):
                    b._apply(r)
            except C.Broken as x:
                return [*out, f"{a}, {day}: {x}"]
            z, w = lines.get((a, day), q.iloc[:0]), own.get((a, day), h.iloc[:0])
            if z.empty:
                out.append(f"{a}, {day}: no line of its equity")
                continue
            z = z.iloc[-1]
            near = lambda x, y: abs(float(x) - float(y)) < .02
            for what, have, want in (("cash", z["cash"], b.cash), ("realized result", z["realized"], b.realized), ("costs", z["fees"], b.fees), ("borrowing", z["borrowed"], b.borrowed), ("positions", z["held"], len(b.held)), ("value of positions", z["long"] + z["short"], w["value"].sum()),
                                     ("equity", z["equity"], b.cash + w["value"].sum()), ("equity against its parts", z["equity"], z["start"] + b.realized + z["unrealized"] - b.fees - b.borrowed + b.corrected)):
                if not near(have, want):
                    out.append(f"{a}, {day}: {what} is {float(have):,.2f}, the entries say {float(want):,.2f}")
            if sorted(zip(w["id"], w["shares"])) != sorted((i, x.shares) for i, x in b.held.items()):
                out.append(f"{a}, {day}: the positions are not those of the entries")
    return out


def unbroken(home) -> bool:
    return not faults(home)


def in_order(x: pd.DataFrame) -> pd.DataFrame:
    """The order in which an account asks for its candidates. Rule version 2: as the board ranks them (class of evidence, a usable condition, readiness, place by its engines), across strategies and holding times; then ticker, shorter holding time first."""
    from barstore.alpha import rank as K
    return x.assign(_c=x["class"].map(K.CLASS), _u=-pd.to_numeric(x["usable"], errors="coerce").fillna(0), _r=x["ready"].map(K.READY).fillna(9), _o=-pd.to_numeric(x["order"], errors="coerce").fillna(-9)).sort_values(["_c", "_u", "_r", "_o", "ticker", "h", "id"], kind="stable").drop(columns=["_c", "_u", "_r", "_o"])


class Book:
    """One account, added up from its entries."""

    def __init__(self, name: str, old: pd.DataFrame, facts: dict[str, dict], W, raw, as_of: str, L: PF.Limits):
        self.name, self.facts, self.W, self.raw, self.as_of, self.L, self.new = name, facts, W, raw, as_of, L, []
        self.cash = self.realized = self.fees = self.borrowed = self.corrected = 0.0
        self.begun, self.known, self.choice = False, set(), []
        self.held: dict[str, Holding] = {}
        self.still: dict[str, float] = {}                                                  # id -> last written value of a holding whose stock the price file no longer knows
        self.over: dict[str, dict] = {}                                                    # id -> the holding as it was, the session it ended, what it made, what was corrected since
        self.orders: dict[str, dict] = {}
        for e in old.to_dict("records"):
            self._apply(e)

    def _apply(self, e: dict) -> None:
        w, i = e["what"], e["id"]
        wrong = {"start": self.begun, "decided": i in self.known, "filled": i not in self.orders, "not filled": i not in self.orders, "half sold": i not in self.held or self.held[i].half > 0, "sold": i not in self.held, "unresolved": i not in self.held, "resolved": i not in self.held}.get(w, False)
        if wrong or (w != "start" and not self.begun):
            raise C.Broken(f"'{w}' of {i or self.name} is written twice or out of order")
        self.begun = True
        if w == "decided":
            self.known.add(i)
        self.cash += e["cash"]
        if w == "corrected":
            self.corrected += e["cash"] if i not in self.held else 0.0                    # of a holding it is part of its open gain from now on
            if i in self.held:
                self.held[i].basis = e["price"]
            elif i in self.over:
                self.over[i]["corrected"] += e["cash"]
                self.over[i]["told"].add(e["note"])
        elif w == "borrowing":
            self.borrowed -= e["cash"]
        else:
            self.realized += e["gain"]
            self.fees += e["fee"]
        if w == "decided":
            self.orders[i] = e
        elif w in ("filled", "not filled"):
            o = self.orders.pop(i)
            if w == "filled":
                self.held[i] = Holding(i, int(e["shares"]), e["price"], e["session"], o["session"], e["note"] == "limit")
        elif w in ("half sold", "sold"):
            h = self.held[i]
            h.gain += e["gain"]
            if w == "half sold":
                h.shares, h.half = h.shares - int(e["shares"]), int(e["shares"])
            else:
                self.over[i] = {"h": self.held.pop(i), "session": e["session"], "sold": int(e["shares"]), "made": h.gain, "corrected": 0.0, "told": set()}
        elif w in ("unresolved", "resolved"):
            self.held[i].kind = "unresolved" if w == "unresolved" else "open"

    def put(self, what: str, s: int, i: str | None = None, shares: int = 0, price: float = np.nan, cash: float = 0.0, gain: float = 0.0, fee: float = 0.0, note: str = "", booked: int | None = None) -> None:
        f = self.facts.get(i, {})
        e = {"account": self.name, "what": what, "session": str(self.W.days[s]), "booked": str(self.W.days[s if booked is None else booked]), "id": i, "ticker": f.get("ticker"), "side": f.get("side"), "plan": f.get("main"), "shares": int(shares), "price": float(price), "cash": float(cash), "gain": float(gain), "fee": float(fee), "note": note, "late": bool(s < self.W.T - 1), "version": VERSION, "known_on": self.as_of}
        self.new.append(e)
        self._apply(e)

    # what a holding is worth
    def unit(self, h: Holding) -> float:
        """One share of the fill in adjusted prices."""
        return float(self.raw[self.W.day[h.at], self.W.pos[self.facts[h.id]["ticker"]]])

    def follow(self, hs: list[Holding]) -> dict[str, dict]:
        """What the plan makes of each holding by tonight's prices, from its written fill."""
        out, W = {}, self.W
        by: dict[tuple, list[Holding]] = {}
        for h in hs:
            f = self.facts[h.id]
            if f["ticker"] not in W.pos:                                                   # nothing can be said about it: it keeps its value until the price file knows it again
                out[h.id] = {"how": F.UNRESOLVED, "out": -1, "px_out": np.nan, "at_open": False, "half_at": -1, "half_px": np.nan, "stale": self.since, "j": -1, "value": self.still[h.id]}
                continue
            by.setdefault((f["side"], int(f["h"]), f["main"]), []).append(h)
        for (side, n, m), g in by.items():
            f = [self.facts[h.id] for h in g]
            t, j = np.array([W.day[x["first"]] for x in f]), np.array([W.pos[x["ticker"]] for x in f])
            p = R.plan(m)
            if p.id != m:
                raise ValueError(f"the plan {m} no longer has the numbers it was written with")
            x = {"how": np.full(len(g), F.OPENED, "int8"), "at": np.array([W.day[h.at] for h in g], "int32"), "px": np.array([h.basis / self.unit(h) for h in g]), "decided": np.array([W.day[h.decided] for h in g], "int32"), "limit": np.array([h.limit for h in g])}
            y = F.hold(W, t, j, SIDE[side], n, x, p.stop, p.exit)
            for k, h in enumerate(g):
                out[h.id] = {a: y[a][k] for a in ("how", "out", "px_out", "at_open", "half_at", "half_px", "stale")} | {"j": int(j[k])}
        return out

    def worth(self, s: int, now: dict, at_open: bool = False) -> dict[str, float]:
        """Value of every holding at the close of session s, or at its open."""
        out = {}
        for i, h in self.held.items():
            y = now[i]
            if "value" in y:
                out[i] = y["value"]
                continue
            stop = y["stale"] if y["stale"] >= 0 else self.W.T
            p = self.W["open"][s, y["j"]] if at_open and s < stop else np.nan
            p = p if np.isfinite(p) else self.W["last"][min(s - at_open, stop - 1), y["j"]]
            out[i] = SIDE[self.facts[i]["side"]] * h.shares * self.unit(h) * float(p)
        return out

    def rate(self, i: str) -> tuple[float, float]:
        """(cost one way, borrowing a year)."""
        f = self.facts[i]
        return float(X.one_way(f["dollars"], f["vol_21"])), float(X.borrow_rate(f["si"], f["dollars"])) if f["side"] == "short" else 0.0

    def leave(self, i: str, s: int, y: dict, px: float, half: bool, note: str, booked: int) -> None:
        h, side = self.held[i], SIDE[self.facts[i]["side"]]
        n, got = h.shares // 2 if half else h.shares, self.unit(h) * float(px)
        fee = n * got * self.rate(i)[0]
        self.put("half sold" if half else "sold", s, i, n, float(px) * float(self.raw[s, y["j"]]), side * n * got - fee, side * n * (got - h.basis), fee, note, booked)

    def sales(self, s: int, now: dict, at_open: bool) -> None:
        for i in list(self.held):
            y = now[i]
            if not at_open and not self.held[i].half and 0 <= y["half_at"] <= s and self.held[i].shares > 1:
                self.leave(i, int(y["half_at"]), y, y["half_px"], True, "half", s)
            if 0 <= y["out"] <= s and (bool(y["at_open"]) == at_open or y["out"] < s):
                self.leave(i, int(y["out"]), y, y["px_out"], False, F.EXIT[int(y["how"])], s)

    def room(self, value: float, worth: dict[str, float]):
        """A function that says how much more of a stock the limits allow, and which one binds; told `take`, it keeps the place."""
        by: dict[str, float] = {}
        for i, v in worth.items():
            by[self.facts[i]["sector"]] = by.get(self.facts[i]["sector"], 0.0) + abs(v)
        used, L = [sum(abs(v) for v in worth.values()), self.cash], self.L

        def ask(i: str) -> tuple[float, str]:
            f = self.facts[i]
            r = {"the most for one stock": (L.name if f["side"] == "buy" else L.short) * value, "the most for its sector": L.sector * value - by.get(f["sector"], 0.0), "the account is full": L.gross * value - used[0], "too large for the stock's daily trading": L.day * float(np.nan_to_num(f["dollars"]))}
            if f["side"] == "buy":
                r["no cash left"] = used[1] / (1 + self.rate(i)[0])
            k = min(r, key=r.get)
            return r[k], k

        def take(i: str, money: float) -> None:
            f = self.facts[i]
            by[f["sector"]] = by.get(f["sector"], 0.0) + money
            used[0] += money
            used[1] -= money * (1 + self.rate(i)[0]) if f["side"] == "buy" else 0.0
        return ask, take

    def fills(self, s: int, now: dict) -> None:
        """Orders of the close before meet the open."""
        W, worth = self.W, self.worth(s, now, True)
        ask, take = self.room(self.cash + sum(worth.values()), worth)
        for i, o in list(self.orders.items()):
            f = self.facts[i]
            if f["ticker"] not in W.pos:
                self.put("not filled", s, i, note="the price file no longer knows this stock")
                continue
            t, j = W.day[f["first"]], W.pos[f["ticker"]]
            x = {k: v[0] for k, v in F.enter(W, np.array([t]), np.array([j]), SIDE[f["side"]], int(f["h"]), R.plan(f["main"]).entry).items()}
            if x["how"] != F.OPENED or x["at"] != s:
                self.put("not filled", s, i, note=F.ENTRY[int(x["how"])] if x["how"] in (F.TOO_FAR, F.NO_TRADE, F.CANCELLED, F.EXPIRED) else "the order was not met")
                continue
            px = float(x["px"]) * float(self.raw[s, j])
            most, why = ask(i)
            n = int(min(o["shares"], max(most, 0) / px + 1e-9))
            if n < max(.25 * o["shares"], 1):
                self.put("not filled", s, i, note=f"at the open: {why}")
                continue
            fee = n * px * self.rate(i)[0]
            self.put("filled", s, i, n, px, -SIDE[f["side"]] * n * px - fee, 0.0, fee, "limit" if x["limit"] else "" if n == o["shares"] else f"{n} of {int(o['shares'])}: {why}")
            take(i, n * px)

    def decide(self, t: int, now: dict, mine: pd.DataFrame) -> None:
        """Shares for the next open, strongest first. Written before it."""
        W, worth = self.W, self.worth(t, now)
        value = self.cash + sum(worth.values())
        ask, take = self.room(value, worth)
        have = {self.facts[i]["ticker"] for i in self.held}
        for place, f in enumerate(in_order(mine).to_dict("records"), 1):
            n_new = len(self.new)
            self.choice.append(c_ := {k: f.get(k) for k in CHOICE} | {"account": self.name, "place": place, "what": "no order", "note": "its plan gives no order for the next open", "version": VERSION, "known_on": self.as_of})
            self._ask(t, f, have, value, ask, take)
            if len(self.new) > n_new:
                c_ |= {"what": self.new[-1]["what"], "note": self.new[-1]["note"]}

    def _ask(self, t: int, f: dict, have: set, value: float, ask, take) -> None:
        W = self.W
        i, j, e = f["id"], W.pos[f["ticker"]], R.plan(f["main"]).entry
        x = {k: v[0] for k, v in F.enter(W, np.array([W.day[f["first"]]]), np.array([j]), SIDE[f["side"]], int(f["h"]), e).items()}
        if x["how"] != F.WAITING or not (e in ("now", "price") or x["decided"] == t):
            return
        px = float(W["last"][t, j]) * float(self.raw[t, j])
        if f["ticker"] in have:
            self.put("passed over", t, i, price=px, note="already holds or orders this stock")
            return
        each = min(EACH, self.L.name if f["side"] == "buy" else self.L.short) * value
        most, why = ask(i)
        n = int(max(min(each, most), 0) / px + 1e-9)
        if n < 1 or n * px < .25 * each:
            self.put("passed over", t, i, price=px, note=why if most < each else "one share costs more than the position")
            return
        self.put("decided", t, i, n, px, note="" if most >= each else why)
        have.add(f["ticker"])
        take(i, n * px)

    def compare(self, t: int) -> None:
        """What tonight's price file would have changed in what is already written."""
        W = self.W
        for i, h in list(self.held.items()):
            if self.facts[i]["ticker"] not in W.pos:
                continue
            a, j = W.day[h.at], W.pos[self.facts[i]["ticker"]]
            p = float(W["open"][a, j]) * self.unit(h)
            if a < t and not h.limit and h.kind == "open" and np.isfinite(p) and abs(p / h.basis - 1) > 1e-3:
                self.put("corrected", t, i, h.shares, p, SIDE[self.facts[i]["side"]] * h.shares * (h.basis - p), note=f"the open of its fill is now {p:.4f}, written as {h.basis:.4f}")
        old = {i: x for i, x in self.over.items() if t - W.day[x["session"]] <= LOOK_BACK and x["session"] < self.as_of and self.facts[i]["ticker"] in W.pos}
        now = self.follow([x["h"] for x in old.values()])
        for i, x in old.items():
            y, h, side = now[i], x["h"], SIDE[self.facts[i]["side"]]
            k = self.unit(h)
            if y["how"] in F.OVER:
                made = side * x["sold"] * (float(y["px_out"]) * k - h.basis)
                if h.half:
                    made += side * h.half * ((float(y["half_px"]) if y["half_at"] >= 0 else float(y["px_out"])) * k - h.basis)
                note = f"by the later prices: {F.EXIT[int(y['how'])]} on {W.days[y['out']]} at {float(y['px_out']) * float(self.raw[y['out'], y['j']]):.4f}"
            elif y["how"] in (F.DOUBT, F.UNRESOLVED):
                made, note = min(x["made"], 0.0), "its price became doubtful: " + ("the gain is taken back until it is proven" if x["made"] > 0 else "the loss stays")
            else:
                continue
            off = made - x["made"] - x["corrected"]
            if abs(off) > max(1.0, 5e-4 * (x["sold"] + h.half) * h.basis) or (y["how"] in (F.DOUBT, F.UNRESOLVED) and note not in x["told"]):
                self.put("corrected", t, i, x["sold"], cash=off, note=note)

    def borrow(self, s: int, worth: dict[str, float]) -> None:
        owed = sum(-v * self.rate(i)[1] for i, v in worth.items() if v < 0) / PF.SESSIONS
        if owed > 0:
            self.put("borrowing", s, cash=-owed)

    def line(self, s: int, now: dict, start: float) -> dict:
        w = self.worth(s, now)
        bad = {i for i in self.held if 0 <= now[i]["stale"] <= s}
        quiet = {i for i in self.held if i not in bad and not np.isfinite(self.W["close"][s, now[i]["j"]])}
        size = lambda ids: sum(abs(w[i]) for i in ids)
        return {"account": self.name, "session": str(self.W.days[s]), "equity": self.cash + sum(w.values()), "cash": self.cash, "long": sum(v for v in w.values() if v > 0), "short": sum(v for v in w.values() if v < 0), "held": len(w), "realized": self.realized,
                "unrealized": sum(v - SIDE[self.facts[i]["side"]] * self.held[i].shares * self.held[i].basis for i, v in w.items()), "fees": self.fees, "borrowed": self.borrowed, "corrected": self.corrected, "unresolved": size(bad), "stale": size(quiet), "orders": len(self.orders), "start": start,
                "spy": float(self.W["spy_c"][s]), "late": bool(s < self.W.T - 1), "known_on": self.as_of}


def night(home, W, seen: pd.DataFrame, as_of: str, stamp: str, late: bool, raw: np.ndarray, code: str = "", start: float = PT.EQUITY, L: PF.Limits = PF.Limits()) -> bool:
    """Adds one evening. W ends on as_of. seen: every opportunity written down so far (FACTS), new ones with first == as_of. late: the next open has passed, so nothing is decided. raw: what an adjusted price of a session must be multiplied with to be the price on the ticket.
    False when the evening is already written; then nothing changes."""
    home = Path(home)
    with C.only_one(home):
        done = log(home)
        if done and done[-1]["as_of"] >= as_of:
            return False
        left = C.set_aside(home, TABLES, stamp)
        if bad := faults(home):
            raise C.Broken("the account book does not add up, so nothing was added: " + "; ".join(bad[:3]))
        return _night(home, W, seen, as_of, stamp, late, raw, code, start, L, done, left)


def _night(home: Path, W, seen: pd.DataFrame, as_of: str, stamp: str, late: bool, raw: np.ndarray, code: str, start: float, L: PF.Limits, done: list[dict], left: list[str]) -> bool:
    t = W.day[as_of]
    begin = W.day[done[-1]["as_of"]] + 1 if done else t
    seen = seen[(seen["ticker"].isin(W.pos) | seen["first"].lt(as_of)) & seen["first"].isin(W.day)].drop_duplicates("id") if len(seen) else pd.DataFrame(columns=FACTS)
    seen = seen.assign(sector=seen["sector"].fillna("Unknown").replace("", "Unknown"))
    seen = seen.assign(**{k: None for k in CHOICE if k not in seen})
    facts, old = seen[FACTS].set_index("id", drop=False).to_dict("index"), entries(home)
    new, hold, lines, choice = [], [], [], []
    last = (x := holdings(home))[x["known_on"] == done[-1]["as_of"]] if done else None
    for name, (side, classes, _) in ACCOUNTS.items():
        past = old[old["account"] == name] if len(old) else old
        b = Book(name, past, facts, W, raw, as_of, L)
        b.since = begin
        b.still = {} if last is None else last[last["account"] == name].set_index("id")["value"].to_dict()
        if not done:
            b.put("start", t, cash=start)
        else:
            b.compare(t)
        now = b.follow(list(b.held.values()))
        for s in range(begin, t + 1) if done else []:
            b.sales(s, now, True)
            if b.orders:
                b.fills(s, now)
                now |= b.follow([h for i, h in b.held.items() if i not in now])
            b.sales(s, now, False)
            b.borrow(s, b.worth(s, now))
            if s == t:
                for i, h in b.held.items():
                    if (now[i]["stale"] >= 0) != (h.kind == "unresolved"):
                        b.put("resolved" if h.kind == "unresolved" else "unresolved", t, i, h.shares, note="" if h.kind == "unresolved" else f"{F.EXIT[int(now[i]['how'])]}: no trusted price since {W.days[min(now[i]['stale'], t)]}, its value stands still")
            lines.append(b.line(s, now, start))
        if not late:
            b.decide(t, now, seen[(seen["first"] == as_of) & (seen["side"] == side) & seen["class"].isin(classes)] if len(seen) else seen)
        if not done:
            lines.append(b.line(t, now, start))
        new += b.new
        choice += b.choice
        w = b.worth(t, now)
        for i, h in b.held.items():
            f, y = facts[i], now[i]
            kind = "unresolved" if y["stale"] >= 0 else "open" if np.isfinite(W["close"][t, y["j"]]) else "stale"
            upto = min(t, y["stale"] - 1) if y["stale"] >= 0 else t
            hold.append({"account": name, "id": i, "ticker": f["ticker"], "side": f["side"], "h": int(f["h"]), "plan": f["main"], "shares": h.shares, "basis": h.basis, "at": h.at, "price": abs(w[i]) / h.shares if "value" in y else float(W["last"][upto, y["j"]]) * float(raw[upto, y["j"]]), "value": w[i], "gain": w[i] - SIDE[f["side"]] * h.shares * h.basis + h.gain, "kind": kind, "known_on": as_of})
    tables = {"entries": pd.DataFrame(new, columns=ENTRY), "holdings": pd.DataFrame(hold, columns=["account", "id", "ticker", "side", "h", "plan", "shares", "basis", "at", "price", "value", "gain", "kind", "known_on"]), "equity": pd.DataFrame(lines)}
    tables["candidates"] = pd.DataFrame(choice, columns=CHOICE)
    for k in ("order", "usable", "rank", "of"):
        tables["candidates"][k] = pd.to_numeric(tables["candidates"][k], errors="coerce").astype(float)
    C.write(home, as_of, tables, {"recorded_at": stamp, "late": late, "sessions": t - begin + 1, "version": VERSION, "code": code} | ({"set_aside": left} if left else {}))
    return True


def summary(home) -> dict:
    """For the page: each account's money, its fall and the S&P 500 fund since the start, what is held and what moved last."""
    q, h, e, out = equity(home), holdings(home), entries(home), {}
    if q.empty:
        return out
    last = log(home)[-1]["as_of"]
    for a, (side, _, words) in ACCOUNTS.items():
        g, x = q[q["account"] == a], e[e["account"] == a]
        if g.empty:
            continue
        z, v = g.iloc[-1], g["equity"] / g["start"]
        mine = h[(h["account"] == a) & (h["known_on"] == last)]
        out[a] = {"side": side, "words": words, "start": g["session"].iloc[0], "begin": float(z["start"]), "sessions": len(g), **{k: round(float(z[k]), 2) for k in ("equity", "cash", "realized", "unrealized", "fees", "borrowed", "corrected", "unresolved", "stale")}, "held": int(z["held"]),
                  "orders": int(((x["what"] == "decided") & (x["known_on"] == last)).sum()), "passed": int(((x["what"] == "passed over") & (x["known_on"] == last)).sum()), "fall": round(float((v / np.maximum(v.cummax(), 1) - 1).min()), 5), "spy": round(float(z["start"] * z["spy"] / g["spy"].iloc[0]), 2),
                  "sold": int((x["what"] == "sold").sum()), "corrections": int((x["what"] == "corrected").sum()), "positions": mine.sort_values("value", key=abs, ascending=False)[["id", "ticker", "h", "shares", "basis", "at", "price", "value", "gain", "kind"]].to_dict("records"),
                  "next": x[(x["what"] == "decided") & (x["known_on"] == last)][["id", "ticker", "shares", "price"]].to_dict("records")}
    return out

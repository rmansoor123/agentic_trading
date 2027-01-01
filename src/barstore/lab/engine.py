"""The strategy test engine asked for in docs/research/2026-12-30-user-testing-feedback.md. It turns signals into trades that could have been made, trade by trade.
A signal is known at the close of its day; nothing is bought before the next session. Prices are dates x stocks arrays. Each day the open comes first: an open past the stop or the target fills
there. After that, a bar that touches both counts as the stop. Its 14 checks are in tests/test_lab_engine.py; no result may be quoted from a version that fails one."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

ENTRIES = ("open", "close", "break", "limit")
COST = 0.001                                              # paid each way when nothing better is known
# Assumptions, not measurements, for an account of up to a few hundred thousand dollars. Each way: half the spread, slippage at the open or on a stop, fees.
LIQUID = ((200e6, 0.0004, 0.0003), (50e6, 0.0007, 0.0005), (0.0, 0.0012, 0.0010))        # dollars a day at least, half spread, slippage
GONE = 10                                                 # sessions without a price to the end of the data before a stock counts as gone rather than halted
BORROW = 0.01                                             # a year, on shorts; hard-to-borrow stocks cost far more and are often not to be had


@dataclass(frozen=True)
class Exit:
    days: int = 21                                        # leave at the close after this many sessions
    stop: float | None = None                             # in average daily ranges from the entry
    stop_at: np.ndarray | None = None                     # dates x stocks: a price level known at the signal, instead of `stop`
    target: float | None = None                           # in multiples of the stop distance
    trail: float | None = None                            # in average daily ranges from the best close so far
    leave: np.ndarray | None = None                       # dates x stocks: the idea is broken at this close, so leave at the next open
    rotate: np.ndarray | None = None                      # per signal day: the session at whose open the list is renewed (month-end rules); `days` is then only a limit


def average_range(high: pd.DataFrame, low: pd.DataFrame, close: pd.DataFrame, n: int = 14) -> pd.DataFrame:
    prev = close.shift(1)
    return np.fmax(high - low, np.fmax((high - prev).abs(), (low - prev).abs())).rolling(n, min_periods=n).mean()


def costs(dollars: np.ndarray) -> np.ndarray:
    """Cost of one way for each stock and day from its usual dollars traded a day."""
    d = np.nan_to_num(np.asarray(dollars, float))
    out = np.empty(d.shape)
    for least, spread, slip in reversed(LIQUID):
        out[d >= least] = spread + slip
    return out


def simulate(w: dict, signal: np.ndarray, side: int, entry: str = "open", out: Exit = Exit(), cost: float | np.ndarray = COST, wait: int = 3, rank: np.ndarray | None = None, borrow: float = 0.0,
             level: np.ndarray | None = None) -> pd.DataFrame:
    """One row a trade. `cost`: one way, one number or dates x stocks (read at the signal). `borrow`: a year, paid by shorts for the sessions held. `w`: open, high, low, close, atr.
    entry: "open" or "close" of the next session; "break": the signal day's high (low for shorts) is passed within `wait` sessions; "limit": price comes back half an average range within
    `wait` sessions. `level` (dates x stocks) replaces the signal day's high or low as the price a "break" waits for. A stock already held is not bought again, unless it was sold at that same open, as in a monthly renewal.

    No price, no trade: a stock that is halted when it should be sold is sold at its next open ("late"). If it never trades again it is closed at its last price ("stopped trading"), which the
    test data has already lowered for companies that failed. The end of the data: a trade that has not ended is kept with how = "open", valued at its last close. `full` says whether the whole
    holding time was there to see. Averages must use `sample(z)`: near the end only stops and targets have ended, so counting those alone would be a biased choice."""
    if entry not in ENTRIES or side not in (1, -1):
        raise ValueError(f"unknown entry or side: {entry}, {side}")
    O, H, L, C, A = (np.asarray(w[k], float) for k in ("open", "high", "low", "close", "atr"))
    T = len(C)
    t, j = np.nonzero(signal)
    look = wait if entry in ("break", "limit") else 1
    t, j = t[t + 1 < T], j[t + 1 < T]
    full = t + look + out.days < T
    e, at = np.full(len(t), np.nan), t + 1
    if entry in ("open", "close"):
        e = (O if entry == "open" else C)[t + 1, j].copy()
    else:
        level = (np.asarray(level, float) if level is not None else H if side > 0 else L)[t, j] if entry == "break" else C[t, j] - side * 0.5 * A[t, j]
        for d in range(1, wait + 1):
            i, there = np.minimum(t + d, T - 1), t + d < T
            o, h, l = O[i, j], H[i, j], L[i, j]
            up = (side > 0) == (entry == "break")              # the order fills when price rises to it
            hit = there & np.isnan(e) & ((h >= level) if up else (l <= level)) & np.isfinite(o)
            e[hit], at[hit] = (np.maximum(o, level) if up else np.minimum(o, level))[hit], i[hit]
    r = A[t, j]
    good = np.isfinite(e) & (e > 0) & (np.isfinite(r) & (r > 0) if (out.stop or out.trail) else True)
    if out.stop_at is not None:
        good &= np.isfinite(out.stop_at[t, j])
    t, j, e, at, r, full = t[good], j[good], e[good], at[good], r[good], full[good]
    n = len(t)
    far = out.stop * r if out.stop else side * (e - out.stop_at[t, j]) if out.stop_at is not None else np.full(n, np.nan)      # what one share risks
    past = np.isfinite(far) & (far <= 0)                       # filled beyond its own stop: nobody can know that before the order fills, so it is sold at once and pays its costs
    line = np.where(np.isfinite(far), e - side * far, -side * np.inf)
    goal = np.where(np.isfinite(far), e + side * (out.target or np.nan) * far, side * np.inf) if out.target else np.full(n, side * np.inf)
    px, end, how = e.copy(), at + out.days, np.full(n, "", dtype=object)
    best, last, last_at = e.copy(), e.copy(), at.copy()
    good_move, bad_move = np.zeros(n), np.zeros(n)
    live, broken, opened = np.ones(n, bool), np.zeros(n, bool), np.zeros(n, bool)      # opened: sold at an open, so the average stock is sold there too
    turn = np.asarray(out.rotate)[t] if out.rotate is not None else np.full(n, -1)

    def close(m, price, when, name, at_open=False):
        px[m], end[m] = np.broadcast_to(price, n)[m], np.broadcast_to(when, n)[m]
        how[m] = np.broadcast_to(np.asarray(name, object), n)[m]
        opened[m] = at_open
        live[m] = False

    close(past, e, at, "stop", True)
    for d in range(0, out.days + 1):
        there = at + d < T
        i = np.minimum(at + d, T - 1)
        o, h, l, c = O[i, j], H[i, j], L[i, j], C[i, j]
        if d == 0 and entry == "close":
            continue
        if d:                                                  # the open comes before anything else that day
            q = live & there & np.isfinite(o)
            close(q & (broken | ((turn >= 0) & (i >= turn))), o, i, np.where(broken, "broken", "renewed"), True)      # the idea broke at an earlier close, or the list is renewed
            q &= live
            low, high = q & (side * (o - line) <= 0), q & (side * (o - goal) >= 0)
            for m in (low, high):
                good_move[m], bad_move[m] = np.maximum(good_move, side * (o / e - 1))[m], np.minimum(bad_move, side * (o / e - 1))[m]
            close(low, o, i, "stop", True)
            close(high & ~low, o, i, "target", True)
        seen = live & there & np.isfinite(c)
        against, favour = (l, h) if side > 0 else (h, l)
        hit = seen & (side * (against - line) <= 0)
        won = seen & ~hit & (side * (favour - goal) >= 0) & (d > 0 or entry == "open")
        m = seen & ~hit
        good_move[m] = np.maximum(good_move, side * (favour / e - 1))[m]
        bad_move[seen] = np.minimum(bad_move, side * (np.where(hit, line, against) / e - 1))[seen]
        close(hit, line, i, "stop")
        close(won, goal, i, "target")
        s = seen & live
        last[s], last_at[s] = c[s], i[s]
        close(s & (d == out.days), c, i, "time")
        s &= live
        if out.trail:
            best[s] = np.where(side * (c - best) > 0, c, best)[s]
            tight = best - side * out.trail * r
            line[s] = np.where(side * (tight - line) > 0, tight, line)[s]
        if out.leave is not None:
            broken[s] = out.leave[i, j][s]
    if live.any():                                             # no price on the last day, or no more data
        later = np.full((T + 1, C.shape[1]), T)                # the next session with an open, from each session on
        for k in range(T - 1, -1, -1):
            later[k] = np.where(np.isfinite(O[k]), k, later[k + 1])
        nxt = later[np.minimum(at + out.days + 1, T), j]
        late = live & (nxt < T)
        close(late, O[np.minimum(nxt, T - 1), j], nxt, "late", True)
        gone = live & (at + out.days < T) & (T - 1 - last_at >= GONE)
        close(gone, last, last_at, "stopped trading")
        still = live.copy()
        close(still, last, np.full(n, T - 1), "open")
        full &= ~still
    z = pd.DataFrame({"t": t, "j": j, "enter": at, "leave": end, "paid": e, "got": px, "gross": side * (px / e - 1), "best": good_move, "worst": bad_move, "how": how, "opened": opened, "full": full})
    z["cost"] = 2 * (cost if np.isscalar(cost) else np.asarray(cost)[t, j]) + (borrow * (z["leave"] - z["enter"]) / 252 if side < 0 else 0.0)
    z["net"] = z["gross"] - z["cost"]
    z["risk"] = np.where(far > 0, far / e, np.nan)
    if rank is not None:
        z["rank"] = np.asarray(rank, float)[t, j]
    return one_at_a_time(z)


def sample(z: pd.DataFrame) -> pd.DataFrame:
    """The trades an average may use: those whose whole holding time lies inside the data."""
    return z[z["full"]].reset_index(drop=True)


def endings(z: pd.DataFrame) -> dict:
    """How the trades ended, and what the end of the data did to them."""
    return {"trades": len(z), "counted": int(z["full"].sum()), "ended but too recent to count": int((~z["full"] & (z["how"] != "open")).sum()), "still open": int((z["how"] == "open").sum()),
            "sold late after a halt": int((z["how"] == "late").sum()), "stopped trading": int((z["how"] == "stopped trading").sum())}


@dataclass(frozen=True)
class Walk:
    how: str                                              # stop, target, time, late, stopped trading, open
    price: float
    k: int                                                # sessions after the entry
    opened: bool


def walk(o, h, l, c, side: int, days: int, stop: float | None = None, target: float | None = None, first_open: bool = True) -> Walk:
    """The rule of `simulate` for one trade bought at o[0], with price levels instead of ranges. Rows are market sessions from the entry on, NaN where the stock did not trade.
    Every screen that follows a single trade uses this, so the same trade has the same result everywhere (tests/test_one_rule.py)."""
    e, last, last_k = float(o[0]), float(o[0]), 0
    past = lambda x, level: level is not None and side * (x - level) <= 0
    beyond = lambda x, level: level is not None and side * (x - level) >= 0
    if past(e, stop):
        return Walk("stop", e, 0, True)
    for k in range(min(days + 1, len(c))):
        if k and o[k] == o[k]:
            if past(o[k], stop):
                return Walk("stop", float(o[k]), k, True)
            if beyond(o[k], target):
                return Walk("target", float(o[k]), k, True)
        if c[k] != c[k]:
            continue
        if past(l[k] if side > 0 else h[k], stop):
            return Walk("stop", float(stop), k, False)
        if beyond(h[k] if side > 0 else l[k], target):
            return Walk("target", float(target), k, False)
        last, last_k = float(c[k]), k
        if k == days:
            return Walk("time", last, k, False)
    for k in range(days + 1, len(o)):
        if o[k] == o[k]:
            return Walk("late", float(o[k]), k, True)
    if len(c) > days and len(c) - 1 - last_k >= GONE:
        return Walk("stopped trading", last, last_k, False)
    return Walk("open", last, len(c) - 1, False)


def market_over(o, c, x: Walk) -> float:
    """What the market made over exactly the time of a trade bought at o[0]; during a day the hour is unknown, so the middle of open and close is used."""
    end = o[x.k] if x.opened else (o[x.k] + c[x.k]) / 2 if x.how in ("stop", "target") else c[x.k]
    return float(end / o[0] - 1)


def follow(bars: pd.DataFrame | None, sessions: list[str], side: int, hold: int, stop: float | None = None, target: float | None = None, market: pd.DataFrame | None = None) -> dict:
    """A trade bought at the open of sessions[0] and sold by the close of session number `hold`, as the screens show it. bars and market: open/high/low/close by date. `sessions`: every market
    day from the entry to today, also after the holding time, because a halted stock is sold when it opens again. `stop` and `target` are prices.
    status: waiting, no_fill (no open that day), open, closed. ret and vs_market are before costs, positive when the trade gains."""
    out = {"status": "waiting", "days": 0, "entry": None, "last": None, "exit_date": None, "how": None, "ret": None, "vs_market": None, "worst": None}
    if not sessions:
        return out
    b = None if bars is None else bars.reindex(sessions)
    if b is None or not b["open"].iloc[0] > 0:
        return out | {"status": "no_fill"}
    o, h, l, c = (b[k].to_numpy(float) if k in b else np.maximum(b["open"], b["close"]).to_numpy(float) if k == "high" else np.minimum(b["open"], b["close"]).to_numpy(float) for k in ("open", "high", "low", "close"))
    x = walk(o, h, l, c, side, hold - 1, stop, target)
    ret, done = side * (x.price / o[0] - 1), x.how != "open"
    bad = (l if side > 0 else h)[: x.k + 1]
    worst = min(0.0, ret, side * (float(np.nanmin(bad) if side > 0 else np.nanmax(bad)) / o[0] - 1) if x.how in ("time", "open") and np.isfinite(bad).any() else 0.0)
    out |= {"status": "closed" if done else "open", "days": x.k + 1, "entry": float(o[0]), "last": x.price, "exit_date": sessions[x.k] if done else None, "how": x.how if done else None, "ret": float(ret), "worst": float(worst)}
    if market is not None:
        m = market.reindex(sessions)
        out["vs_market"] = float(ret - side * market_over(m["open"].to_numpy(float), m["close"].to_numpy(float), x))
    return out


def market_days(dates: pd.Series) -> np.ndarray:
    """The sessions in a table of many stocks: days on which at least a fifth as many stocks have a price as usual (a few stray bars on holidays do not make a session)."""
    n = dates.value_counts()
    return np.sort(n.index[n >= 0.2 * n.median()].to_numpy())


def forward_returns(rows: pd.DataFrame, horizons, sessions=None) -> pd.DataFrame:
    """For scoring signals: from the open of the next session to the close `h` sessions after the signal, for each row of `rows` (ticker, date, open, close; one row a stock and day).
    The rule of `walk`: days are market sessions; no price at the next open, no return; halted at the end, sold at the next open; gone for good, the last close; not over yet, NaN."""
    days = market_days(rows["date"]) if sessions is None else np.sort(np.asarray(list(sessions), dtype=object))
    code = pd.factorize(rows["ticker"], sort=True)[0].astype("int64")
    day = pd.Index(days).get_indexer(rows["date"])
    T, wide = len(days), len(days) + max(horizons) + 2
    order = np.lexsort((day, code))
    order = order[day[order] >= 0]
    o, c = (rows[k].to_numpy("float64")[order] for k in ("open", "close"))
    seen = np.isfinite(o) & (o > 0) & np.isfinite(c)
    keys, o, c = (code * wide + day)[order][seen], o[seen], c[seen]
    me = code * wide + day
    n = len(keys)
    find = lambda k: np.minimum(np.searchsorted(keys, k), max(n - 1, 0))
    out = {"entry_px": np.full(len(rows), np.nan)}
    if not n:
        return pd.DataFrame(out | {f"fwd_{h}d": out["entry_px"] for h in horizons}, index=rows.index)
    a = find(me + 1)
    buys = (day >= 0) & (keys[a] == me + 1)
    entry = np.where(buys, o[a], np.nan)
    end_of = np.searchsorted(keys, (code + 1) * wide) - 1                # the stock's last row
    gone = T - 1 - keys[np.maximum(end_of, 0)] % wide >= GONE
    out["entry_px"] = entry
    for h in horizons:
        b = np.searchsorted(keys, me + h)
        there = b <= end_of
        x = np.minimum(b, n - 1)
        px = np.where(there, np.where(keys[x] == me + h, c[x], o[x]), np.where(gone & (day + h < T), c[np.maximum(end_of, 0)], np.nan))
        out[f"fwd_{h}d"] = np.where(buys & (day + h < T), px / entry - 1.0, np.nan)
    return pd.DataFrame(out, index=rows.index)


def one_at_a_time(z: pd.DataFrame) -> pd.DataFrame:
    z = z.sort_values(["j", "enter", "t"], kind="stable")
    keep, stock, until = np.zeros(len(z), bool), -1, -1
    for k, (j, a, b, h) in enumerate(zip(z["j"].to_numpy(), z["enter"].to_numpy(), z["leave"].to_numpy(), z["opened"].to_numpy())):
        if j != stock or a >= until:
            keep[k], stock, until = True, j, b + (not h)
    return z[keep].sort_values(["enter", "j"], kind="stable").reset_index(drop=True)


def reached(w: dict, t: int, j: int, side: int, level: float) -> bool:
    """Did stock j trade at an entry level on session t: through it from below for a buy, from above for a short?"""
    return bool(w["high"][t, j] >= level if side > 0 else w["low"][t, j] <= level)


def against_average(z: pd.DataFrame, w: dict, eligible: np.ndarray, side: int, entry: str = "open") -> pd.Series:
    """What the average eligible stock made over exactly the same time, held not rebalanced. Bought when the trade was: at the open, or the close for entry "close". Sold when the trade was: at the open
    if the trade left there, at the close if it left there. For anything filled during a day the hour is unknown, so the middle between that day's open and close is used. Eligible as known at the signal's close."""
    O, C = (np.asarray(w[k], float) for k in ("open", "close"))
    last = pd.DataFrame(C).ffill().to_numpy()
    first_open = np.where(np.isfinite(O), O, np.vstack([np.full((1, O.shape[1]), np.nan), last[:-1]]))       # a stock without an open that day is worth its last close
    exits = {"open": first_open, "close": last, "middle": (first_open + last) / 2}
    buys = {"open": O, "close": C, "break": (O + C) / 2, "limit": (O + C) / 2}[entry]
    when = np.where(z["opened"], "open", np.where(z["how"].isin(["stop", "target"]), "middle", "close"))
    seen, out = {}, np.empty(len(z))
    for k, key in enumerate(zip(z["enter"].to_numpy(), z["leave"].to_numpy(), when)):
        if key not in seen:
            a, b, x = key
            ok = eligible[a - 1] & np.isfinite(buys[a]) & (buys[a] > 0) & np.isfinite(exits[x][b])
            seen[key] = float(np.mean(exits[x][b, ok] / buys[a, ok] - 1)) if ok.any() else np.nan
        out[k] = side * seen[key]
    return pd.Series(out, z.index)


def steadiness(x: pd.Series, day: pd.Series, hold: float) -> tuple[float, float]:
    """(t, the edge a rule like this needs to reach t = 3). Monthly averages, because trades of one month move together; longer holds overlap, so they count for less."""
    m = x.groupby(day.astype(str).str[:7]).mean().dropna()
    if len(m) < 12 or m.std() == 0:
        return float("nan"), float("nan")
    se = m.std() / len(m) ** 0.5 * max(1.0, hold / 21) ** 0.5
    return float(m.mean() / se), float(3 * se)


def portfolio(z: pd.DataFrame, w: dict, side: int, slots: int = 20, start: int = 0) -> pd.DataFrame:
    """Daily value of an account that starts at 1 and holds at most `slots` trades, each 1/slots of its value when opened, best `rank` first when there are more signals than room.
    It never borrows: a purchase is cut to the cash there is, and shorts together are never opened beyond the account's own value. Sales at the open pay for purchases at that open; sales
    later in the day do not. A stock that stopped trading ties up its money until GONE sessions after its last price: nobody knows on the last day that it is the last. Each trade pays its own `cost` (both ways and borrowing), half when opened and half when closed. `short_of_cash`: purchases cut or skipped that day."""
    C, O = pd.DataFrame(np.asarray(w["close"], float)).ffill().to_numpy(), np.asarray(w["open"], float) if "open" in w else None
    by_day = {d: g for d, g in z.groupby("enter")}
    cash, held, rows = 1.0, [], []
    for d in range(start, len(C)):
        stay = []
        for p in held:                                         # sales at the open come first and free their place
            if p["leave"] == d and p["early"]:
                cash += side * p["n"] * p["got"] - p["fee"]
            else:
                stay.append(p)
        at_open = lambda p: O[d, p["j"]] if O is not None and np.isfinite(O[d, p["j"]]) else C[d - 1, p["j"]]
        out_there = sum(p["n"] * at_open(p) for p in stay)
        value, cut, opened_to = cash + side * out_there, 0, np.nan
        if d in by_day and len(stay) < slots and value > 0:
            g = by_day[d]
            g = g.sort_values("rank", ascending=False, kind="stable") if "rank" in g else g
            have = {p["j"] for p in stay}
            for x in g[~g["j"].isin(have)].head(slots - len(stay)).itertuples(index=False):
                room = cash / (1 + x.cost / 2) if side > 0 else value - out_there
                size = min(value / slots, room)
                cut += size < value / slots - 1e-12
                if size <= 1e-9:
                    continue
                stay.append({"j": x.j, "n": size / x.paid, "leave": len(C) if x.how == "open" else x.leave + GONE if x.how == "stopped trading" else x.leave, "got": x.got, "early": x.opened and x.leave > d, "fee": x.cost / 2 * size})
                cash -= side * size + x.cost / 2 * size
                out_there += size
            opened_to = out_there / value
        still = []
        for p in stay:
            if p["leave"] == d:
                cash += side * p["n"] * p["got"] - p["fee"]
            else:
                still.append(p)
        held = still
        worth = sum(p["n"] * C[d, p["j"]] for p in held)
        now = cash + side * worth
        rows.append((d, now, len(held), worth / now if now > 0 else np.nan, cash, opened_to, cut))
    return pd.DataFrame(rows, columns=["d", "value", "held", "invested", "cash", "opened_to", "short_of_cash"]).set_index("d")


def account(v: pd.Series) -> dict:
    r = v.pct_change().dropna()
    return {"a_year": float(v.iloc[-1] ** (252 / len(v)) - 1), "worst_fall": float((v / v.cummax() - 1).min()), "sharpe": float(r.mean() / r.std() * 252 ** 0.5) if r.std() > 0 else 0.0}


def stage(early: float, late: float, t: float, need: float, small: float = 0.005) -> str:
    """The evidence label for one tested version. A rule is rejected only when even a small edge can be ruled out."""
    if not np.isfinite(t):
        return "Inconclusive"
    if t >= 3 and early > 0 and late > 0:
        return "Under validation"                          # still has to pass ranking, account and unseen-year tests
    if t >= 2 and early > 0 and late > 0:
        return "Promising"
    mean = t * need / 3
    return "Rejected" if mean + 2 * need / 3 < small else "Inconclusive"

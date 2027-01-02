"""What a plan makes of an opportunity, day by day, by rules that know only what was known. The studies, the evening and the paper trades use this one follower.
Time: an opportunity is seen at the close of session t and its time is over at the close of session t + h, whatever the day of entry, so that every plan is measured on the same opportunity over the same days.
Entry: orders decided at a close are filled at the next open; a limit is filled during a day only when the price went through it.
Exit: a stop or target touched during a day counts at its price, or at the open when the day opens beyond it; both on one day: the stop, unless the day opened beyond the target. A signal at a close sells at the next open. No trade that day: the order waits
for the next open. The time is over on a day without a trade: sold at the next open, and every day until then counts. Never traded again: the last price only if the company is proven to have left the exchange, otherwise the trade has no result."""
from __future__ import annotations

import numpy as np

from barstore.trade import rules as R

OPENED, WAITING, EXPIRED, TOO_FAR, NO_TRADE, CANCELLED = range(6)
ENTRY = {OPENED: "opened", WAITING: "waiting for its entry", EXPIRED: "expired: the entry never came", TOO_FAR: "not filled: opened too far away", NO_TRADE: "not filled: did not trade at the next open", CANCELLED: "withdrawn: went against it before the entry"}
RUNNING, STOP, TARGET, TIME, SIGNAL, ENDED, HALTED, UNRESOLVED, DOUBT, NEVER = range(10)
EXIT = {RUNNING: "open", STOP: "stop", TARGET: "target", TIME: "end of the time", SIGNAL: "exit rule", ENDED: "left the exchange, last price", HALTED: "halted, still held", UNRESOLVED: "no longer traded, no proof why", DOUBT: "crosses a doubtful price", NEVER: "no entry"}
OVER = (STOP, TARGET, TIME, SIGNAL, ENDED)                                                 # exits with a price somebody could have had


def _at(a, i, j):
    return np.asarray(a[i, j], "float64")


def enter(W, t: np.ndarray, j: np.ndarray, side: int, h: int, how: str) -> dict[str, np.ndarray]:
    """{how: code, at: session of the entry, px, decided: the close at which the order was given, limit: filled during the day}."""
    O, H, L, C, V = (W[k] for k in ("open", "high", "low", "close", "volume"))
    T, n, s = W.T, len(t), side
    sd, c0 = _at(W["sd"], t, j), _at(W["last"], t, j)
    u = sd * h ** .5
    out = {"how": np.full(n, NO_TRADE, "int8"), "at": np.full(n, -1, "int32"), "px": np.full(n, np.nan), "decided": np.full(n, -1, "int32"), "limit": np.zeros(n, bool)}
    top = W["hi20"] if s > 0 else W["lo20"]
    ready = np.isfinite(sd) & np.isfinite(c0)
    out["how"][ready] = WAITING
    level = _at(top, t, j)
    if how == "retest":
        level = _at(top, np.maximum(t - 5, 0), j)
    elif how in R.BREAKS:
        level = _at(top, np.maximum(t - 1, 0), j)
    wait = np.flatnonzero(ready & (np.isfinite(level) | np.isin(how, ("now", "price", "confirm", "pullback", "base"))))
    out["how"][np.setdiff1d(np.flatnonzero(ready), wait)] = EXPIRED
    last = 0 if how == "now" else min({"confirm": 3, "wait1": 1, "wait2": 2, "wait3": 3, "strength": 3, "calm": 7}.get(how, R.VALID[h]), h - 1)
    best, broke, dipped = c0.copy(), np.zeros(n, bool), np.zeros(n, bool)
    with np.errstate(all="ignore"):
        if how in ("retest", "pullback"):
            for k in range(5, 0, -1):
                c = _at(W["last"], np.maximum(t - k + 1, 0), j)
                broke |= s * (c - level) > 0
                best = np.fmax(s * best, s * c) * s
        if how == "pullback":
            dipped = s * (c0 / best - 1) <= -1.5 * sd
        v0, back = _at(V, t, j), np.zeros(n, bool)
        for k in range(0, last + 1):
            if not len(wait):
                break
            d = t[wait] + k
            there = d < T
            wait, d = wait[there], d[there]                                                # the rest keep WAITING
            jj, c = j[wait], _at(C, d, j[wait])
            if k:
                off = s * (_at(W["last"], d, jj) / c0[wait] - 1) <= -R.CANCEL * u[wait]
                out["how"][wait[off]] = CANCELLED
                wait, d, jj, c = (x[~off] for x in (wait, d, jj, c))
            go = np.zeros(len(wait), bool)
            if how == "now":
                go[:] = True
            elif how == "price":
                if k + 1 <= last:                                                          # one more day of the limit order
                    i = d + 1
                    some = i < T
                    q, i = wait[some], i[some]
                    lim = c0[q] * (1 - s * R.ZONE * sd[q])
                    o, far = _at(O, i, j[q]), _at(L if s > 0 else H, i, j[q])
                    a = s * (lim - o) >= 0
                    b = ~a & np.isfinite(o) & (s * (lim - far) > R.THROUGH * lim)
                    f = a | b
                    z = q[f]
                    out["how"][z], out["at"][z], out["px"][z], out["decided"][z], out["limit"][z] = OPENED, i[f], np.where(a, o, lim)[f], t[z], b[f]
                    wait = np.setdiff1d(wait, z, assume_unique=True)
                continue
            elif how == "breakout":
                go = (k > 0) & (s * (c - level[wait]) > 0)
            elif how == "confirm":
                go = (k > 0) & (s * (c / c0[wait] - 1) >= .5 * sd[wait])
            elif how == "retest":
                lv = level[wait]
                near = s * (_at(L if s > 0 else H, d, jj) / lv - 1) <= .5 * sd[wait]
                go = broke[wait] & near & (s * (c - lv) > 0) & (k > 0)
                broke[wait] |= s * (c - lv) > 0
            elif how == "pullback":
                was = _at(W["last"], np.maximum(d - 1, 0), jj)
                go = (k > 0) & dipped[wait] & (s * (c - was) > 0) & (s * (c - _at(W["ma50"], d, jj)) > 0)
                best[wait] = np.fmax(s * best[wait], s * np.where(np.isfinite(c), c, best[wait])) * s
                dipped[wait] |= s * (c / best[wait] - 1) <= -1.5 * sd[wait]
            elif how == "base":
                hi = np.nanmax(np.stack([_at(H, np.maximum(d - m, 0), jj) for m in range(1, 6)]), 0)
                lo = np.nanmin(np.stack([_at(L, np.maximum(d - m, 0), jj) for m in range(1, 6)]), 0)
                go = (k > 0) & ((hi - lo) / lo <= .75 * 1.6 * 5 ** .5 * sd[wait]) & (s * (c - (hi if s > 0 else lo)) > 0)
            elif how in ("wait1", "wait2", "wait3"):
                go = (k == last) & (s * (c - level[wait]) > 0)
            elif how == "strength":
                m = W["spy_c"]
                go = (k == last) & (s * (c - level[wait]) > 0) & (s * (c / c0[wait] - m[d] / m[t[wait]]) > 0)
            elif how == "calm":
                go = (k >= 2) & (s * (c - level[wait]) > 0) & (_at(V, d, jj) <= .6 * v0[wait])
            elif how == "recover":
                go = (k > 0) & back[wait] & (s * (c - level[wait]) > 0)
                back[wait] |= s * (c - level[wait]) < 0
            else:
                raise KeyError(how)
            go = np.broadcast_to(np.asarray(go, bool), len(wait)) & np.isfinite(c if k else np.ones(len(wait)))
            q, i = wait[go], d[go] + 1
            out["decided"][q] = d[go]
            some = i < T
            q, i = q[some], i[some]
            o, near_ = _at(O, i, j[q]), _at(W["last"], i - 1, j[q])
            z = np.where(~np.isfinite(o), NO_TRADE, np.where(s * (o / near_ - 1) > R.CHASE * sd[q], TOO_FAR, OPENED))
            out["how"][q] = z
            f = z == OPENED
            out["at"][q[f]], out["px"][q[f]] = i[f], o[f]
            wait = wait[~go]                                                               # one order an opportunity: not filled at its open is not filled
    over = wait[t[wait] + last < T] if how != "price" else wait[t[wait] + last < T]
    out["how"][over] = EXPIRED
    return out


def levels(W, t, j, side: int, h: int, e: np.ndarray, decided: np.ndarray, stop: str) -> np.ndarray:
    """The first stop of each trade (NaN: none), from what was known when the order was given."""
    _, _, units, most = R.STOPS[stop]
    sd = _at(W["sd"], t, j)
    if units is not None:
        return e * (1 - side * np.minimum(units * sd * h ** .5, most))
    if stop == "level":
        lv = _at(W["lo20"] if side > 0 else W["hi20"], np.maximum(decided, 0), j) * (1 - side * .25 * sd)
        away = np.clip(side * (1 - lv / e), .25 * sd * h ** .5, most)
        return e * (1 - side * np.where(np.isfinite(away), away, most))
    return np.full(len(t), np.nan)


def hold(W, t: np.ndarray, j: np.ndarray, side: int, h: int, x: dict, stop: str = "usual", exit: str = "target", target: float | None = None, until: np.ndarray | None = None) -> dict[str, np.ndarray]:
    """What became of the trades opened in x (enter()). how, out (session), px_out, ret (before costs, of the whole position), days (sessions held, first and last included), mae, mfe (furthest against and for it until the exit), stop0, gap (loss beyond the
    stop because the day opened there), half_at, half_px (a part sold before), late (sold after its time because nothing traded), at_open (sold at an open), lvl (the stop now), stale (the first session without a price that can be trusted; -1: none). A trade without a result has no exit: no session, no price. target: in units, instead of the rule's."""
    O, H, L, C = (W[k] for k in ("open", "high", "low", "close"))
    T, n, s = W.T, len(t), side
    sd = _at(W["sd"], t, j)
    u, e, on = sd * h ** .5, x["px"].astype(float), x["how"] == OPENED
    end = t + h if until is None else until
    out = {"how": np.where(on, RUNNING, NEVER).astype("int8"), "out": np.full(n, -1, "int32"), "px_out": np.full(n, np.nan), "gap": np.zeros(n), "half_at": np.full(n, -1, "int32"), "half_px": np.full(n, np.nan), "late": np.zeros(n, bool), "at_open": np.zeros(n, bool)}
    if target is None and exit == "target":
        target = R.TARGET
    lvl = levels(W, t, j, s, h, e, x["decided"], stop)
    out["stop0"] = lvl.copy()
    b = np.full(n, np.nan) if target is None else target * u
    b = np.minimum(b, .95) if s < 0 else b                                                # a price cannot fall by more than all of itself
    goal = e * (1 + s * b)
    half = e * (1 + s * (np.minimum(R.HALF_AT * u, .95) if s < 0 else R.HALF_AT * u)) if exit == "half" else np.full(n, np.nan)
    sig = [W.signal(k, s, h) for k in {stop, exit} & set(R.SIGNALS)]
    best, far, near = e.copy(), e.copy(), e.copy()                                        # best for the stop that moves; far, near: furthest for and against
    last, pend = e.copy(), np.zeros(n, bool)
    live = np.flatnonzero(on)
    k = 0
    with np.errstate(all="ignore"):
        while len(live):
            i = x["at"][live] + k
            go = (i < T) & (i <= end[live])
            live, i = live[go], i[go]
            if not len(live):
                break
            jj = j[live]
            o, hi, lo, c = _at(O, i, jj), _at(H, i, jj), _at(L, i, jj), _at(C, i, jj)
            inside = (k == 0) & x["limit"][live]                                          # bought during the day: what the day did before is not known
            o = np.where(inside, e[live], o)
            sell = pend[live] & np.isfinite(o)
            up, dn = (hi, lo) if s > 0 else (lo, hi)
            bad = ~sell & (s * (lvl[live] - dn) >= 0)
            hit = ~sell & ~inside & (s * (up - goal[live]) >= 0)
            first = hit & (~bad | (s * (o - goal[live]) >= 0))
            bad &= ~first
            part = ~sell & ~bad & ~first & ~inside & (out["half_at"][live] < 0) & (s * (up - half[live]) >= 0)
            q = live[part]
            out["half_at"][q], out["half_px"][q] = i[part], np.where(s * (o - half[live]) >= 0, o, half[live])[part]
            px = np.select([sell, first, bad], [o, np.where(s * (o - goal[live]) >= 0, o, goal[live]), np.where(s * (o - lvl[live]) <= 0, o, lvl[live])], np.nan)
            done = sell | first | bad
            q = live[done]
            out["how"][q] = np.select([sell, first, bad], [SIGNAL, TARGET, STOP], RUNNING)[done]
            out["out"][q], out["px_out"][q] = i[done], px[done]
            out["at_open"][q] = (sell | (first & (s * (o - goal[live]) >= 0)) | (bad & (s * (o - lvl[live]) <= 0) & ~inside))[done]
            out["gap"][q] = np.where(bad, np.minimum(s * (px / lvl[live] - 1), 0), 0.0)[done]
            far[q], near[q] = s * np.fmax(s * far[q], s * px[done]), s * np.fmin(s * near[q], s * px[done])
            keep = ~done
            live, i, jj, c, up, dn = live[keep], i[keep], jj[keep], c[keep], up[keep], dn[keep]
            far[live], near[live] = s * np.fmax(s * far[live], s * up), s * np.fmin(s * near[live], s * dn)
            last[live] = np.where(np.isfinite(c), c, last[live])
            final = (i == end[live]) & np.isfinite(c)
            q = live[final]
            out["how"][q], out["out"][q], out["px_out"][q] = TIME, i[final], c[final]
            live, i, jj, up = live[~final], i[~final], jj[~final], up[~final]
            best[live] = s * np.fmax(s * best[live], s * up)                              # moves the stop from the next session on
            for m in sig:
                pend[live] |= m[i, jj]
            if stop == "trail":
                away = np.minimum(R.STOPS["trail"][2] * u[live], R.STOPS["trail"][3])
                lvl[live] = s * np.fmax(s * lvl[live], s * best[live] * (1 - s * away))
            if exit == "lock":
                ahead = s * (best[live] / e[live] - 1) >= R.LOCK_FROM * u[live]
                new = best[live] * (1 - s * R.LOCK_BY * u[live])
                lvl[live] = np.where(ahead, np.where(np.isfinite(lvl[live]), s * np.fmax(s * lvl[live], s * new), new), lvl[live])
            k += 1
        left = np.flatnonzero(out["how"] == RUNNING)                                      # not sold by the end: nothing traded on the last day, or the end has not come
        q = left[end[left] < T]
        nxt = W["next_open"][np.minimum(end[q] + 1, T), j[q]]
        f = nxt < T
        z = q[f]
        out["how"][z], out["out"][z], out["px_out"][z], out["late"][z], out["at_open"][z] = np.where(pend[z], SIGNAL, TIME), nxt[f], _at(O, nxt[f], j[z]), True, True
        far[z], near[z] = s * np.fmax(s * far[z], s * out["px_out"][z]), s * np.fmin(s * near[z], s * out["px_out"][z])
        q = left[out["how"][left] == RUNNING]
        silent = T - 1 - W["ends"][j[q]]
        gone = silent >= R.GONE
        z = q[gone & ~W["lost"][j[q]]]
        out["how"][z], out["out"][z], out["px_out"][z] = ENDED, W["ends"][j[z]], _at(W["last"], W["ends"][j[z]], j[z])
        out["how"][q[gone & W["lost"][j[q]]]] = UNRESOLVED
        out["how"][q[~gone & (silent > 0)]] = HALTED
        closed = out["out"] >= 0
        now = np.where(closed, out["px_out"], np.where(on, _at(W["last"], np.full(n, T - 1), j), np.nan))
        ret = s * (now / e - 1)
        cut = out["half_at"] >= 0
        ret = np.where(cut, .5 * s * (out["half_px"] / e - 1) + .5 * ret, ret)
        last_ = np.where(closed, out["out"], T - 1)
        cross = on & (W["doubted"][np.minimum(last_ + 1, T), j] != W["doubted"][np.minimum(x["at"] + 1, T), j])
        out["how"][cross] = DOUBT
        # no price to sell at, so nothing was sold: from the first doubtful session on its value stands still and its money stays tied
        out["stale"] = np.where(out["how"] == UNRESOLVED, W["ends"][j] + 1, -1).astype("int32")
        for i in np.flatnonzero(cross):
            out["stale"][i] = x["at"][i] + 1 + np.argmax(W["doubted"][x["at"][i] + 2:last_[i] + 2, j[i]] != W["doubted"][x["at"][i] + 1, j[i]])
        none = np.isin(out["how"], (UNRESOLVED, DOUBT))
        out["out"][none], out["px_out"][none], out["at_open"][none], out["late"][none], out["gap"][none] = -1, np.nan, False, False, 0.0
        undone = none & (out["half_at"] >= np.where(out["stale"] < 0, T, out["stale"]))
        out["half_at"][undone], out["half_px"][undone] = -1, np.nan
        closed, last_ = out["out"] >= 0, np.where(none, np.maximum(out["stale"] - 1, x["at"]), last_)
        out["ret"] = np.where(np.isin(out["how"], (UNRESOLVED, DOUBT, NEVER)), np.nan, ret)
        out["days"] = np.where(on, last_ - x["at"] + 1, 0).astype("int32")
        out["mfe"], out["mae"] = np.where(on & ~cross, s * (far / e - 1), np.nan), np.where(on & ~cross, s * (near / e - 1), np.nan)
        out["lvl"], out["goal"] = np.where(closed, np.nan, lvl), goal
        out["pend"] = pend & ~closed
    return out


def average(W, x: dict, y: dict, side: int) -> dict[str, np.ndarray]:
    """What the average stock and the S&P fund did, on the trade's side, between the same two moments: avg, spy. A limit counts from the open, a stop or target touched during the day to the close."""
    on = (x["how"] == OPENED) & (y["out"] >= 0)
    a, b = np.where(on, x["at"], 0), np.where(on, y["out"], 0)
    f = lambda m: np.where(on, side * (np.where(y["at_open"], W[f"{m}_o"][b], W[f"{m}_c"][b]) / W[f"{m}_o"][a] - 1), np.nan)
    return {"avg": f("avg"), "spy": f("spy")}


def trade(W, t, j, side: int, h: int, p: R.Plan) -> tuple[dict, dict]:
    t, j = np.asarray(t), np.asarray(j)
    x = enter(W, t, j, side, h, p.entry)
    return x, hold(W, t, j, side, h, x, p.stop, p.exit)


def cost(dollars, swing, si, side: int, days, hard: bool = False) -> np.ndarray:
    """Both ways and, for a short, borrowing for the sessions it was really held."""
    from barstore.lab import execution as X
    c = 2 * X.one_way(dollars, swing)
    return c + (X.borrow_hard if hard else X.borrow_rate)(si, dollars) * np.asarray(days, float) / X.YEAR if side < 0 else c

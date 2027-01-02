"""The Daily Book as a real account: cash, whole shares, orders, costs, borrowing, halts. Rules fixed on 2027-01-01 before any result (docs/research/2027-01-01-phase-4-rules.md, part C).

Repaired on 2027-01-01 (docs/research/2027-01-01-phase-4-1-and-5-rules.md, 2 to 4).

Decided at the close of a session, filled at the open of the next one (`delay` later if asked). An order that cannot be filled (no open, over 1% of the usual daily dollars, no cash or no room) waits for the next session until it is
done or a new decision replaces it. Long and short: each side is worth the equity, the S&P fund takes out the market's part. Buys only: the long side alone.
Limits hold at the fill, not at the decision: sales and covers come first; then purchases and new shorts are cut so that at the prices paid and after costs buys-only cash is never under zero and everything together is at most twice
the equity. At a close with less equity than CALL of the gross value there is a margin call: everything is cut back at the next open.
A stock without a price stays in the account at its last one, and its capital stays tied: until it trades again or, when its ending is proven, GONE sessions after its last price. An unproven ending is never settled.
Nothing after a session is read on that session. Prices are adjusted for splits and dividends, so a dividend is earned by longs and paid by shorts; shares are whole at the price of their day."""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

from barstore.lab import engine as E, execution as X

NAMES, KEEP, SESSIONS, CALL = 100, 0.30, 252, 0.30
WILD, REAL, BURST = (0.5, 2.0), 10.0, 3.0                             # a day's move that needs confirming; the largest rise believed; the trading that confirms it
RELIEF = 1.25                                                         # held positions this far over a limit at a close are cut back to it from the next open on, as far as they can be sold
STEP, AGAINST = 0.10, 2.0                                             # the size of the book moves only when it is this far off; a matched short is covered once it is this many units (its swing over the holding time) against us
GROSS, SHARE_OF_DAY, DRIFT = 2.0, 0.01, 2.0                           # most gross value in equities; largest order as a share of a day's dollars; a kept name is cut back once it is twice its size


@dataclass(frozen=True)
class Limits:
    """What an account may hold at most, as shares of its equity; checked at the decision and again at the prices paid."""
    name: float = 0.04                                                # one stock bought
    short: float = 0.02                                               # one stock sold short: its loss has no end
    sector: float = 0.25                                              # both sides of one sector together
    gross: float = GROSS
    net: float = 0.30                                                 # bought minus sold short, without the hedge; not for a buys-only account
    dollars: float = 20e6                                             # only stocks that trade this much a day
    hard: bool = False                                                # may it short what is probably hard to borrow?


@dataclass(frozen=True)
class Version:
    name: str
    every: int = 1                                                    # sessions between decisions
    keep: bool = False                                                # a name stays while it is among the best 30% of its sector
    parts: int = 1                                                    # the book is split into this many parts, one renewed each day
    smooth: int = 0                                                   # half-life of the score's average, in sessions
    liquid: float = 0.0                                               # only names that trade this much a day
    both: bool = True                                                 # long and short with hedge, or buys only
    names: int = NAMES                                                # a side
    least: int = 5                                                    # names a part buys, whatever its share of `names`
    limits: Limits | None = None
    exact: bool = False                                               # staggered: the book holds `names` in all. Without it a part buys names // parts and at least `least`: with one name a day a book of 63 parts holds 63, whatever `names` says
    swings: bool = False                                              # (exact only) a position is sized by one over the usual daily swing, next to what the book holds, instead of evenly
    spread: bool = False                                              # (exact only) each new name comes from the sector furthest below its share of the scored names
    part: float = 0.0                                                 # (exact only) this share of the beta of every buy is taken out: by its matched short (Market.pair) where there is one, otherwise by the S&P fund. The buys are never more than the equity
    beta: float | None = None                                         # the whole book is cut back while the average beta of what it holds times its size is above this
    recall: int = 0                                                   # matched shorts are called back after this many sessions (0: never)
    distinct: bool = False                                            # a part takes only names that no other part holds; otherwise a score that hardly changes buys the same few stocks day after day


VERSIONS = [Version("Every day"), Version("Every week", 5), Version("Every two weeks", 10), Version("Every month", 21), Version("Every day, names kept", 1, True), Version("Every week, names kept", 5, True),
            Version("Every two weeks, names kept", 10, True), Version("Every month, names kept", 21, True), Version("A fifth a day", parts=5), Version("A tenth a day", parts=10), Version("A 21st a day", parts=21),
            Version("Every week, names kept, smoothed score", 5, True, smooth=5), Version("Every week, names kept, liquid only", 5, True, liquid=50e6)]


@dataclass
class Market:
    days: np.ndarray
    names: np.ndarray
    open: np.ndarray                                                  # dates x names, adjusted; the last column is the S&P fund
    close: np.ndarray                                                 # carried forward while a stock does not trade
    raw: np.ndarray                                                   # close as traded, carried forward
    dollars: np.ndarray                                               # usual dollars a day, known at the close
    swing: np.ndarray
    short: np.ndarray                                                 # share of the stock sold short, known at the close (NaN unknown)
    settle: np.ndarray                                                # the session on which a proven ending is paid out at the last price (T or more: never)
    score: np.ndarray
    sector: np.ndarray
    beta: np.ndarray
    down: np.ndarray | None = None                                    # its own order for shorts, NaN for a stock that may not be shorted; then `score` is for buys alone, and a place nobody qualifies for stays cash
    dial: np.ndarray | None = None                                    # the size of the whole book wanted at each close, 0 to 1; followed in steps of STEP
    pair: np.ndarray | None = None                                    # dates x stocks x choices: the stocks to sell short with a buy decided at that close, best first, -1 for none
    group: np.ndarray | None = None                                   # the sector the limits count, where `sector` does not hold it


def two_sides(up: np.ndarray, dn: np.ndarray, n: int) -> tuple[np.ndarray, np.ndarray]:
    """(buys, shorts) as indices: the best n of each among those that qualified for that side. A stock that qualified for both says nothing and is in neither. Fewer than n when fewer qualify."""
    both = np.isfinite(up) & np.isfinite(dn)
    best = lambda x: (i := np.flatnonzero(np.isfinite(x) & ~both))[np.lexsort((i, -x[i]))][:n]
    return best(up), best(dn)


def within(money: np.ndarray, group: np.ndarray, value: float, L: Limits, both: bool) -> np.ndarray:
    """Shares (0 to 1) by which positions worth `money` are cut so that they fit: one stock, its sector, bought against sold."""
    m, cap = money.copy(), np.where(money > 0, L.name, L.short) * value
    with np.errstate(all="ignore"):
        m *= np.minimum(1.0, np.where(m != 0, cap / np.abs(m), 1.0))
        by = np.bincount(group, np.abs(m), minlength=int(group.max()) + 1)
        m *= np.minimum(1.0, np.where(by > 0, L.sector * value / by, 1.0))[group]
        if both:
            a, b = m[m > 0].sum(), -m[m < 0].sum()
            if a - b > L.net * value:
                m[m > 0] *= (b + L.net * value) / a
            elif b - a > L.net * value:
                m[m < 0] *= (a + L.net * value) / b
        return np.where(money != 0, m / money, 1.0)


def even(add: np.ndarray, net: float, value: float, L: Limits) -> np.ndarray:
    """Shares (0 to 1) by which new orders worth `add` are cut so that bought minus sold short, `net` before them, stays within its limit at the prices paid. An order that cannot be filled is not in `add`: what is left of the other side is
    cut to fit. When the market already carried the account over its limit, orders may only bring it back."""
    out, a, b, cap = np.ones(len(add)), add[add > 0].sum(), -add[add < 0].sum(), L.net * value
    if net + a - b > cap and a > 0:
        out[add > 0] = min(1.0, max(0.0, cap - net + b) / a)
    elif net + a - b < -cap and b > 0:
        out[add < 0] = min(1.0, max(0.0, cap + net + a) / b)
    return out


def strain(held: np.ndarray, group: np.ndarray, value: float, L: Limits, both: bool) -> dict[str, float]:
    """Each exposure of positions worth `held` as a multiple of its limit: over 1 is a breach. New orders never make one; prices, covers and stocks that cannot be sold do. held: stocks only, without the hedge."""
    if value <= 0:
        return {k: np.inf for k in ("name", "sector", "gross", "net")}
    by = np.bincount(group, np.abs(held), minlength=int(group.max()) + 1)
    return {"name": float((np.abs(held) / np.where(held >= 0, L.name, L.short)).max() / value), "sector": float(by.max() / value / L.sector), "gross": float(np.abs(held).sum() / value / (L.gross if both else 1.0)),
            "net": float(abs(held.sum()) / value / L.net) if both else 0.0}


def slots(counts: np.ndarray, n: int) -> np.ndarray:
    """Places a side for each sector by its share of the scored names (largest remainder, at most half its names), as book/construct.py."""
    exact = counts / max(counts.sum(), 1) * n
    base = np.floor(exact).astype(int)
    rest = n - base.sum()
    if rest > 0 and counts.sum():
        base[np.argsort(-(exact - base), kind="stable")[:rest]] += 1
    return np.minimum(base, counts // 2)


def choose(score: np.ndarray, sector: np.ndarray, n: int, long: np.ndarray | None = None, short: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """(longs, shorts) as indices. `long`, `short`: names held now that may stay while they are among the best KEEP of their sector."""
    ok = np.flatnonzero(np.isfinite(score))
    codes, group = np.unique(sector[ok], return_inverse=True)
    place = slots(np.bincount(group, minlength=len(codes)), n)
    out = ([], [])
    for g, k in enumerate(place):
        m = ok[group == g]
        if k == 0 or not len(m):
            continue
        down = m[np.lexsort((m, -score[m]))]
        for side, order, held in ((0, down, long), (1, m[np.lexsort((m, score[m]))], short)):
            stay = [] if held is None else [x for x in order[: max(k, int(np.ceil(KEEP * len(m))))] if held[x]][:k]
            have = set(stay)
            out[side].extend(stay + [x for x in order if x not in have][: k - len(stay)])
    a, b = np.array(out[0], int), np.array(out[1], int)
    both = np.intersect1d(a, b)
    return np.setdiff1d(a, both), np.setdiff1d(b, both)


def best_of(score: np.ndarray, n: int, sector: np.ndarray | None, held: np.ndarray, names: int) -> np.ndarray:
    """The n best to buy. With sectors: one after another, each from the sector whose held names are furthest below its share of the scored ones."""
    ok = np.flatnonzero(np.isfinite(score))
    order = ok[np.lexsort((ok, -score[ok]))]
    if sector is None or not len(ok):
        return order[:n]
    size = int(sector.max()) + 1
    goal, have, out = np.bincount(sector[ok], minlength=size) / len(ok) * names, np.bincount(sector[held], minlength=size).astype(float), []
    for _ in range(min(n, len(ok))):
        left = order[~np.isin(order, out)]
        g = max(np.unique(sector[left]), key=lambda c: (goal[c] - have[c], -c))
        out.append(int(left[sector[left] == g][0]))
        have[g] += 1
    return np.array(out, int)


def smoothed(score: np.ndarray, half: int) -> np.ndarray:
    return pd.DataFrame(score).ewm(halflife=half, min_periods=1, ignore_na=True).mean().where(np.isfinite(score)).to_numpy("float32")


def _checked(v: Version) -> None:
    if (v.swings or v.spread) and not v.exact or v.exact and (v.parts < 2 or v.both):
        raise ValueError("swings and spread need exact; exact is for a staggered account that only buys")
    if v.part and not (v.exact and v.limits is not None and v.limits.net >= 1):
        raise ValueError("a part hedge belongs to an exact account that buys, with limits that leave room for more bought than sold")


def run(M: Market, v: Version, equity: float = 200_000.0, times: float = 1.0, delay: int = 0, first: int = 0, last: int | None = None, log: list | None = None, hard: bool = False, lost_worth: float = 1.0,
        thin: float | None = None, state: dict | None = None, quiet: set[int] | frozenset = frozenset()) -> pd.DataFrame:
    """One row a session: equity, cash, long, short, hedge, held, traded, orders, waiting (orders not or not fully filled), fees, borrowed (cost), largest (name, share of equity), sector (largest gross share), at the close;
    filled_gross (gross value over equity right after new positions were opened, at the fill prices; none on a day without: a gap alone can carry old ones over the limit, but then nothing is added), call (margin call), stuck (share of equity in stocks without a price for GONE sessions).
    net: bought minus sold short as a share of equity, without the hedge; over: the largest exposure as a multiple of its limit at the close, breach: which one, if it is over 1 (only what is held already can do that), relief: it is cut back.
    `times`: costs and borrowing multiplied (0: none). `hard`: borrowing at the hard case. `thin`: this rate a year for stocks under $20M a day. `lost_worth`: what a long is worth once its prices stopped for GONE sessions without proof.
    `log` collects (session, name, shares in adjusted units, price, cost).
    `state`: an account that goes on where it stood at the close of first - 1 (trade/shadow.py): units, goal, cash, owner, dial, entry, age, silent, count, call. Empty: it starts now. It is filled with how the account stands at the end.
    `quiet`: sessions at whose close nothing is decided, because nobody wrote a decision down in time. Orders of before stay; the part whose turn it was keeps what it holds until its next turn."""
    _checked(v)
    T, N = M.close.shape
    last, S = T - 1 if last is None else last, N - 1
    score = smoothed(M.score, v.smooth) if v.smooth else M.score
    units, goal, cash = np.zeros(N), np.zeros(N), float(equity)
    owner = np.zeros((v.parts, N)) if v.parts > 1 else None              # staggered: what each part holds
    queue: list[tuple[int, np.ndarray]] = []
    rows, call, seen = [], False, np.full(N, first)
    dial, entry, age, count = 1.0, np.full(N, np.nan), np.zeros(N, int), 0                # size of the book; matched shorts: price at the decision and sessions since
    if state:
        state.pop("paid", None)
        units, goal, cash, dial, entry, age, count, call = (state[k].copy() if isinstance(state[k], np.ndarray) else state[k] for k in ("units", "goal", "cash", "dial", "entry", "age", "count", "call"))
        owner, seen = None if owner is None else state["owner"].copy(), first - 1 - state["silent"]
    both = v.both or v.part > 0                                        # is anything sold short?
    worth_ = np.ones(N)
    limits, group = v.limits, M.sector if M.group is None else M.group
    top = limits.gross if limits else GROSS
    close = np.nan_to_num(M.close)                                    # a stock that is not listed yet has no price and is worth nothing here
    for s in range(first, last + 1):
        O, C = M.open[s], close[s] * worth_
        before = close[s - 1] * worth_ if s else C
        fees = traded = borrowed = 0.0
        orders = waiting = 0
        paid = np.flatnonzero((units != 0) & (M.settle == s))             # a proven ending is paid out
        if len(paid):
            cash += float((units[paid] * before[paid]).sum())
            if state is not None:
                state.setdefault("paid", []).extend((s, int(j), -float(units[j]), float(before[j]), 0.0) for j in paid)
            units[paid] = goal[paid] = 0.0
            if owner is not None:
                owner[:, paid] = 0.0
        while queue and queue[0][0] <= s:
            goal = queue.pop(0)[1].copy()
        if call:                                                       # cut back to what the account may carry
            g = float(np.abs(units * before).sum())
            goal = units * min(1.0, max(cash + float((units * before).sum()), 0.0) * (top if both else 1.0) / max(g, 1e-9))
        want, filled = goal - units, np.nan
        k = np.flatnonzero(np.abs(want * before) > 1.0)                  # less than a dollar is rounding
        if len(k):
            can = np.isfinite(O[k]) & (O[k] > 0)
            waiting += int((~can).sum())
            k = k[can]
            at, usual_ = O[k], np.nan_to_num(M.dollars[max(s - 1, 0), k])
            most = SHARE_OF_DAY * usual_
            most[k == S] = np.inf
            usual = np.maximum(usual_, 1e5)                                # unknown trading: nothing can be ordered, see `most`
            share = M.raw[max(s - 1, 0), k] / np.maximum(close[max(s - 1, 0), k], 1e-9)      # one share in adjusted units
            swing = M.swing[max(s - 1, 0), k]
            fee_of = lambda x: times * np.abs(x) * X.one_way(usual, swing, x)
            full = want[k]
            q = np.sign(full) * np.minimum(np.abs(full), most / at)
            have = units[k]
            back = np.where(q * have < 0, np.sign(q) * np.minimum(np.abs(q), np.abs(have)), 0.0)      # sales and covers
            some = np.abs(back) < np.abs(have) - 1e-9                          # the last of a position may leave a part of a share, from dividends
            back = np.where(some, np.sign(back) * np.floor(np.abs(back) / share + 1e-6) * share, back)
            new_ = np.where(some & (q * have < 0), 0.0, q - back)
            x = back * at
            f1 = fee_of(x)
            cash -= float(x.sum() + f1.sum())
            units[k] += back
            px = np.where(np.isfinite(O) & (O > 0), O, before)
            value, gross = cash + float((units * px).sum()), float(np.abs(units * px).sum())
            if limits is not None and np.abs(new_).sum() > 0:                  # limits are shares of what is left after the costs of these orders; a gap may have made the order larger than it was meant to be
                value -= float(fee_of(new_ * at).sum())
                i = k < S
                j, now = k[i], units * px
                room = np.where(new_[i] > 0, limits.name, limits.short) * value - np.abs(now[j])
                new_[i] = np.sign(new_[i]) * np.minimum(np.abs(new_[i]), np.maximum(room, 0.0) / at[i])
                by = np.bincount(group, np.abs(now[:S]), minlength=int(group.max()) + 1)
                add = np.bincount(group[j], np.abs(new_[i] * at[i]), minlength=len(by))
                new_[i] *= np.minimum(1.0, np.maximum(limits.sector * value - by, 0.0) / np.maximum(add, 1e-9))[group[j]]
                if both:
                    new_[i] *= even(new_[i] * at[i], float(now[:S].sum()), value, limits)
            y = new_ * at
            need, f2 = float(np.abs(y).sum()), float(fee_of(y).sum())
            if need > 0:
                room = (top * value - gross) / (need + top * f2) if both else cash / (need + f2)
                y_share = np.floor(np.abs(new_) * min(1.0, max(room, 0.0)) / share + 1e-6) * share
                new_ = np.sign(new_) * y_share
                if limits is not None and both:                          # whole shares may have taken more from one side than from the other
                    i = k < S
                    f = even(new_[i] * at[i], float((units * px)[:S].sum()), value - f2, limits)
                    new_[i] = np.where(f < 1, np.sign(new_[i]) * np.floor(np.abs(new_[i]) * f / share[i] + 1e-6) * share[i], new_[i])
                y = new_ * at
            f2 = fee_of(y)
            cash -= float(y.sum() + f2.sum())
            units[k] += new_
            done, fee = back + new_, f1 + f2
            waiting += int((np.abs(done) * at < np.abs(full) * at - np.maximum(share * at, 1.0)).sum())
            worth = np.abs(back * at) + np.abs(y)
            fees, traded, orders = float(fee.sum()), float(worth.sum()), int((worth > 0).sum())
            value = cash + float((units * px).sum())
            filled = float(np.abs(units * px).sum()) / value if value > 0 and np.abs(y).sum() > 0 else np.nan
            if log is not None:
                log.extend(z for z in zip([s] * len(k), k.tolist(), done.tolist(), at.tolist(), fee.tolist()) if z[2])
        seen = np.where(np.isfinite(O), s, seen)
        silent = (s - seen >= E.GONE) & (units != 0)
        if lost_worth < 1 and silent.any():
            worth_ = np.where(silent & (units > 0) & (M.settle >= T), lost_worth, worth_)
            C = close[s] * worth_
        held = units * C
        down = held < 0
        if down.any() and times:
            rate = (X.borrow_hard if hard else X.borrow_rate)(M.short[s, down], M.dollars[s, down])
            if hard and v.part and down[S]:                                # the hard case is about the stocks: the index fund is always easy to borrow
                rate[-1] = X.borrow_rate(M.short[s, S:], M.dollars[s, S:])[0]
            if thin is not None:
                rate = np.where(np.nan_to_num(M.dollars[s, down]) < X.THIN, np.maximum(rate, thin), rate)
            borrowed = times * float((-held[down] * rate).sum()) / SESSIONS
            cash -= borrowed
        value = cash + float(held.sum())
        g, st = np.abs(held[:S]), held[:S]
        by, all_ = np.bincount(group, g, minlength=int(group.max()) + 1), float(np.abs(held).sum())
        call = bool(both and all_ > 0 and value < CALL * all_)
        over = strain(st, group, value, limits, both) if limits is not None else None
        relief = over is not None and max(over.values()) > RELIEF
        rows.append((s, value, cash, float(st[st > 0].sum()), float(st[st < 0].sum()), float(held[S]), int((st > 0).sum()), int((st < 0).sum()), traded, orders, waiting, fees, borrowed, float(g.max() / value), float(by.max() / value), filled, call,
                     float(np.abs(held[silent]).sum() / value), float(st.sum() / value), max(over.values()) if over else np.nan, max(over, key=over.get) if over and max(over.values()) > 1 + 1e-9 else "", relief))
        if value <= 0.05 * equity:
            break                                                       # wiped out
        if s in quiet:
            continue
        if s >= last and state is None:                                 # an account that goes on decides at its last close too
            continue
        if owner is None and (s - first) % v.every:
            if relief and value > 0 and not call:                         # between two decisions: cut back to the limits what prices carried over them; what cannot be sold stays and waits
                cut_ = np.ones(N)
                cut_[:S] = within(st, group, value, limits, both)
                queue.append((s + 1 + delay, units * cut_))
            continue
        # the decision at this close
        x = score[s].copy()
        x[~(np.isfinite(O[:S]) & (C[:S] > 0))] = np.nan
        if v.liquid:
            x[~(M.dollars[s, :S] >= v.liquid)] = np.nan
        low = None
        if M.down is not None:
            low = np.where(np.isfinite(O[:S]) & (C[:S] > 0), M.down[s], np.nan)
            if v.liquid:
                low[~(M.dollars[s, :S] >= v.liquid)] = np.nan
        barred = np.zeros(S, bool)
        if limits is not None:
            thin_ = ~(M.dollars[s, :S] >= limits.dollars)
            x[thin_] = np.nan
            barred = np.zeros(S, bool) if limits.hard else X.availability(M.short[s, :S], M.dollars[s, :S]) == X.HARD
            if low is not None:
                low[thin_ | barred] = np.nan
        if not np.isfinite(x).any() and (low is None or (not np.isfinite(low).any() and owner is None and not units.any())):
            continue
        whole = lambda d, j: np.floor(d / M.raw[s, j] + 1e-9) * M.raw[s, j] / C[j]            # dollars -> whole shares at today's traded price, in adjusted units
        new = np.zeros(N)
        if owner is None:
            a, b = two_sides(x, low, v.names) if low is not None else choose(x, M.sector, v.names, *((units[:S] > 0, units[:S] < 0) if v.keep else (None, None)))
            b = b[~barred[b]]
            for side, j, n in ((1, a, len(a) if low is None else v.names), (-1, b if v.both else b[:0], len(b) if low is None else v.names)):
                each = value / max(n, 1)
                now = side * units[j] * C[j]
                stay = (now > 0) & (now <= DRIFT * each) if v.keep else np.zeros(len(j), bool)
                new[j] = side * np.where(stay, side * units[j], whole(each, j))
        else:
            p = (s - first + count) % v.parts
            n = v.names * (p + 1) // v.parts - v.names * p // v.parts if v.exact else max(v.names // v.parts, v.least)
            if v.distinct:
                there = (np.delete(owner, p, 0)[:, :S] != 0).any(0)
                x[there] = np.nan
                if low is not None:
                    low[there] = np.nan
            if v.exact and low is None:
                a, b = best_of(x, n, group if v.spread else None, (np.delete(owner, p, 0)[:, :S] > 0).any(0), v.names), np.zeros(0, int)
            else:
                a, b = two_sides(x, low, n) if low is not None else choose(x, M.sector, n)
            b = b[~barred[b]]
            mine = np.zeros(N)
            for side, j in ((1, a), (-1, b if v.both else b[:0])):
                if v.exact:
                    calm = 1 / np.maximum(np.nan_to_num(M.swing[s, :S], nan=.03), .004)
                    there = side * np.delete(owner, p, 0)[:, :S].sum(0) > 0
                    there[j] = True
                    mine[j] = side * whole(value / v.names * (calm[j] / calm[there].mean() if v.swings and len(j) else np.ones(len(j))), j)
                else:
                    mine[j] = side * whole(value / v.parts / max(len(j) if low is None else n, 1), j)
            if v.part and M.pair is not None:                                 # each buy brings its matched short, and both leave with their part
                rest = np.delete(owner, p, 0)
                taken = (rest != 0).any(0) | (mine != 0)
                beta_ = np.clip(np.where(np.isfinite(M.beta[s]), M.beta[s], 1.0), .25, 3)
                for i in a:
                    q_ = next((int(x_) for x_ in M.pair[s, i] if x_ >= 0 and not taken[x_] and np.isfinite(O[x_]) and C[x_] > 0), -1)
                    if q_ >= 0 and mine[i] > 0:
                        taken[q_] = True
                        mine[q_] = -whole(v.part * mine[i] * C[i] * beta_[i] / beta_[q_], q_)
                        entry[q_], age[q_] = C[q_], 0
            owner[p] = mine
            if v.part and M.pair is not None:
                sold = np.flatnonzero((owner[:, :S] < 0).any(0))
                age[sold] += 1
                unit = np.nan_to_num(M.swing[s, sold], nan=.03) * v.parts ** .5
                off = (C[sold] / entry[sold] - 1 >= AGAINST * unit) | ((age[sold] > v.recall) if v.recall else False)
                owner[:, sold[off]] = 0.0
            new = owner.sum(0)
        if limits is not None:
            new[:S] *= within(new[:S] * C[:S], group, value, limits, both)
        if M.dial is not None or v.beta is not None:
            want_ = 1.0 if M.dial is None or not np.isfinite(M.dial[s]) else float(np.clip(M.dial[s], 0, 1))
            if v.beta is not None:
                b_ = float((new[:S] * C[:S] * np.clip(np.where(np.isfinite(M.beta[s]), M.beta[s], 1.0), -1, 3)).sum()) / max(value, 1e-9)
                want_ = min(want_, v.beta / b_) if b_ > v.beta else want_
            if abs(want_ - dial) >= STEP or (want_ == 1.0 and dial > 1 - STEP):
                dial = want_
            new = new * dial
        if v.part:
            long_ = float((new[:S] * C[:S]).clip(min=0).sum())
            if long_ > value > 0:
                new *= value / long_
                owner *= value / long_
        if both:
            beta = np.clip(np.where(np.isfinite(M.beta[s]), M.beta[s], 1.0), -1, 3)
            if v.part:                                                 # what the matched shorts do not take out, the fund does
                x_ = new[:S] * C[:S]
                new[S] = -max(v.part * float((x_ * beta)[x_ > 0].sum()) + float((x_ * np.clip(beta, .25, 3))[x_ < 0].sum()), 0.0) / C[S]
            else:
                new[S] = -float((new[:S] * C[:S] * beta).sum()) / C[S]
        size_of = float(np.abs(new * C).sum())
        most = (top if both else 1.0) * value
        if size_of > most:                                             # never more than the account may carry
            new *= most / size_of
            if owner is not None:
                owner *= most / size_of
        queue.append((s + 1 + delay, new))
    if state is not None:
        state |= {"units": units, "goal": queue[-1][1] if queue else goal, "cash": cash, "owner": owner, "dial": dial, "entry": entry, "age": age, "silent": s - seen, "count": count + s - first + 1, "call": call}
    out = pd.DataFrame(rows, columns=["s", "equity", "cash", "long", "short", "hedge", "longs", "shorts", "traded", "orders", "waiting", "fees", "borrowed", "largest", "sector", "filled_gross", "call", "stuck", "net", "over", "breach", "relief"])
    return out.assign(date=M.days[out["s"]]).set_index("date")


def measure(d: pd.DataFrame, spy: pd.Series, average: pd.Series | None = None) -> dict:
    """What an account did over a stretch of its life. spy, average: daily returns by date."""
    from barstore.lab import evidence as V
    r = d["equity"].pct_change().dropna()
    if len(r) < 60:
        return {"sessions": len(r)}
    e, yrs, m = d["equity"] / d["equity"].iloc[0], len(r) / SESSIONS, spy.reindex(r.index).fillna(0.0)
    beta = float(np.cov(r, m)[0, 1] / m.var())
    b = V.bootstrap(r, pd.Series(r.index, r.index), 21)
    month = (1 + r).groupby(r.index.str[:7]).prod() - 1
    f = lambda x: round(float(x), 5)
    grow = lambda x: float((1 + x).prod()) ** (1 / yrs) - 1
    out = {"sessions": len(r), "total": f(e.iloc[-1] - 1), "a_year": f(max(e.iloc[-1], 1e-9) ** (1 / yrs) - 1), "swing": f(r.std() * SESSIONS ** .5), "sharpe": f(r.mean() / r.std() * SESSIONS ** .5), "worst_fall": f((e / e.cummax() - 1).min()),
           "months_up": f((month > 0).mean()), "worst_month": f(month.min()), "beta": f(beta), "alpha": f((r.mean() - beta * m.mean()) * SESSIONS), "spy_a_year": f(grow(m)),
           "low": f(b["low"] * SESSIONS) if b else None, "high": f(b["high"] * SESSIONS) if b else None, "p": round(b["p"], 4) if b else None,
           "turnover": f((d["traded"] / d["equity"]).sum() / yrs), "fees": f((d["fees"] / d["equity"]).sum() / yrs), "borrowed": f((d["borrowed"] / d["equity"]).sum() / yrs), "names": f((d["longs"] + d["shorts"]).mean()),
           "largest": f(d["largest"].quantile(.99)), "sector": f(d["sector"].mean()), "gross": f(((d["long"] - d["short"] + d["hedge"].abs()) / d["equity"]).mean()), "waiting": f(d["waiting"].sum() / max(d["orders"].sum(), 1)),
           "most_gross": f(np.nanmax(d["filled_gross"])), "least_cash": f((d["cash"] / d["equity"]).min()), "calls": int(d["call"].sum()), "stuck": f(d["stuck"].mean())}
    if d["over"].notna().any():
        out |= {"most_net": f(d["net"].abs().max()), "breach_days": f((d["over"] > 1 + 1e-9).mean()), "most_over": f(d["over"].max()), "breaches": {str(k): int(n) for k, n in d.loc[d["breach"].ne(""), "breach"].value_counts().items()}, "relief_days": int(d["relief"].sum())}
    if average is not None:
        out["average_a_year"] = f(grow(average.reindex(r.index).fillna(0.0)))
    return out


def shuffled(M: Market, seed: int) -> Market:
    """The same market with scores that belong to other stocks: what the trading alone does."""
    k = np.random.default_rng(seed).permutation(M.score.shape[1])
    return replace(M, score=np.where(np.isfinite(M.score), M.score[:, k], np.nan).astype("float32"))


def unbelievable(c: np.ndarray, dollars: np.ndarray) -> np.ndarray:
    """dates x stocks: a move beyond halving or doubling that the trading does not confirm. lab/doubts.py looks only at stocks over $20M a day; an account can still hold one that fell far below that, where missing reverse splits and
    prices after a delisting are common ($0.003 one day, $127 the next). Believed only if the stock also had a price the session before, no more than REAL times that, and BURST times its usual dollars changed hands. Known at the close."""
    with np.errstate(all="ignore"):
        last = pd.DataFrame(c).ffill().shift(1).to_numpy()
        m = c / last
        usual = pd.DataFrame(dollars).rolling(20, min_periods=5).median().ffill(limit=5).shift(1).to_numpy()
        there = np.vstack([np.zeros((1, c.shape[1]), bool), np.isfinite(c[:-1])])
        return ((m < WILD[0]) | (m > WILD[1])) & ~(there & (m <= REAL) & (dollars >= BURST * usual))


def proven(src: str, names: list[str], last: list[str]) -> np.ndarray:
    """For each name: does endings.parquet prove that the company left when its prices stop?"""
    from barstore.lab import endings
    f = next((p for p in (Path(src, "endings.parquet"), Path(src, "testset/endings.parquet")) if p.exists()), None)
    if f is None:
        return np.zeros(len(names), bool)
    e = pd.read_parquet(f)
    e = e[e["kind"].isin(endings.RESOLVED)]
    same, loose = dict(zip(e["ticker"], e["last"].astype(str).str[:10])), dict(zip(endings.symbol(e["ticker"]), e["last"].astype(str).str[:10]))
    when = [same.get(n) or loose.get(n) for n in names]
    return np.array([w is not None and abs((pd.Timestamp(w) - pd.Timestamp(d)).days) <= 7 for w, d in zip(when, last)])


def load(src: str, scores: pd.DataFrame, short: pd.DataFrame | None = None, start: str | None = None) -> Market:
    """scores: date, ticker, sector, beta, score, and `group`: the sector the limits count, if `sector` is not that. short: date (known from), ticker, share of the stock sold short."""
    from barstore.lab import fast_bars
    days = np.sort(scores["date"].astype(str).unique())
    spy = pd.read_parquet(f"{src}/bars.parquet", columns=["ticker", "date"], filters=[("ticker", "==", "SPY")])["date"].astype(str)
    lead = sorted(x for x in spy if (start or days[0]) <= x <= max(days[-1], spy.max()))
    early = [x for x in sorted(spy) if x < lead[0]][-40:]
    names = np.sort(scores["ticker"].unique())
    w = fast_bars.tables(src, [*names, "SPY"], [*early, *lead][0], lead[-1], [*early, *lead], true_dividends=True)
    cols = [*[x for x in names if x in w["close"]], "SPY"]
    real = w["volume"][cols] > 0
    c, o, raw = w["close"][cols].where(real), w["open"][cols].where(real), w["raw_close"][cols].where(real)
    full = c.ffill()
    from barstore.lab import doubts
    bad = doubts.jumps(c.to_numpy(float), raw.to_numpy(float), w["volume"][cols].to_numpy(float))
    bad |= unbelievable(c.to_numpy(float), (raw * w["volume"][cols]).to_numpy(float))
    f = next((p for p in (Path(src, "doubts.parquet"), Path(src, "testset/doubts.parquet")) if p.exists()), None)
    if f is not None:
        z = pd.read_parquet(f)
        z = z[z["doubt"] & z["kind"].isin(["split", "unexplained"]) & z["ticker"].isin(cols) & z["date"].isin(c.index)]
        bad[c.index.get_indexer(z["date"]), c.columns.get_indexer(z["ticker"])] = True
    step = (full / full.shift(1)).where(full.shift(1).notna(), 1.0).mask(bad, 1.0)               # a move counts as it was; only on a day whose price record is doubtful there is none
    chain = step.cumprod() * full.bfill().iloc[0]
    chain = chain.where(full.notna())
    o = o / c * chain                                                                          # the open keeps its place against its close
    dollars = (raw * w["volume"][cols]).rolling(20, min_periods=10).median().ffill(limit=5)
    swing = c.pct_change(fill_method=None).clip(-.5, 1).rolling(21, min_periods=10).std().ffill(limit=5)
    last = np.where(c.notna().any(), c.shape[0] - 1 - c.notna().to_numpy()[::-1].argmax(0), -1)
    settle = np.where(proven(src, cols, [str(c.index[i]) for i in last]), last - len(early) + E.GONE, len(lead))
    cut = lambda x: x.iloc[len(early):].to_numpy("float64")
    at, idx = pd.Index(lead), pd.Index(cols[:-1])
    t, j = at.get_indexer(scores["date"].astype(str)), idx.get_indexer(scores["ticker"])
    k = (t >= 0) & (j >= 0)

    def wide(x):
        out = np.full((len(lead), len(idx)), np.nan, "float32")
        out[t[k], j[k]] = x.to_numpy("float32")[k]
        return out
    sec = scores.drop_duplicates("ticker", keep="last").set_index("ticker")["sector"].reindex(idx).fillna("Unknown")
    si = np.full((len(lead), len(cols)), np.nan)
    if short is not None and len(short):
        q = short[short["ticker"].isin(idx)].pivot_table(index="date", columns="ticker", values="share", aggfunc="last").reindex(columns=idx)
        q = q.reindex(sorted({*q.index, *lead})).ffill(limit=45).reindex(lead)
        si[:, :-1] = q.to_numpy()
    own = scores.drop_duplicates("ticker", keep="last").set_index("ticker")["group"].reindex(idx).fillna("Unknown") if "group" in scores else None
    return Market(np.array(lead), np.array(cols, object), cut(o), cut(chain), cut(raw.ffill()), cut(dollars), cut(swing), si, settle, wide(scores["score"]), pd.factorize(sec, sort=True)[0], wide(scores["beta"]),
                  group=None if own is None else pd.factorize(own, sort=True)[0])

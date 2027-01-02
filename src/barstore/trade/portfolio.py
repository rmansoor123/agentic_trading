"""Trades in an account that has only so much money. Takes trades that were already followed (trade/follow.py) and decides, at each open and from what is known then, which are opened and how large. Limits hold at every fill. Prices can carry a held
position over a limit: nothing new is added then, and the breach is counted; positions are not assumed to be saleable. A trade without a result is never sold: its value stands still at the last price that can be trusted, and its money stays tied."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from barstore.lab import engine as E
from barstore.trade import follow as FL

SESSIONS = 252


@dataclass(frozen=True)
class Limits:
    name: float = 0.04
    short: float = 0.02
    sector: float = 0.25
    gross: float = 1.0
    net: float = 0.30                                   # only for an account with both sides
    day: float = 0.01                                   # an order as a share of the stock's usual dollars a day
    swing: float = 0.15                                 # expected swing a year, for the size `fitted`


def wish(size: str, x: pd.DataFrame, L: Limits) -> np.ndarray:
    """The share of equity each trade would like, before any limit but its own. x: side, sd, vol_21, away (distance to the stop; NaN without one)."""
    cap = np.where(x["side"].to_numpy() > 0, L.name, L.short)
    if size == "equal":
        w = np.full(len(x), .02)
    elif size == "swing":
        w = .02 * .02 / np.maximum(x["vol_21"].fillna(.03).to_numpy(float), .004)
    else:
        w = .005 / np.maximum(x["away"].fillna(.35).to_numpy(float), .01)
    return np.minimum(w, cap)


def run(W, x: pd.DataFrame, size: str = "equal", L: Limits = Limits(), equity: float = 200_000.0, first: int | None = None, last: int | None = None, log: list | None = None) -> pd.DataFrame:
    """x, one row a trade that found its entry: j, side, at, px, out (-1: not over), px_out, at_open, half_at, half_px, away, sd, vol_21, dollars, sector (a number), order (larger first), fee (one way), rate (borrowing a year), group (the stock: one
    open trade each), how (code of the exit, optional), stale (the first session without a trusted price, optional; -1: none). Returns equity, long, short, held and the exposures at every close; log collects (session, row, units, price, what)."""
    sold = x["out"].to_numpy() >= 0
    if (sold & ~np.isfinite(x["px_out"].to_numpy(float))).any() or ("how" in x and (sold & ~np.isin(x["how"], FL.OVER)).any()):
        raise ValueError("a trade without a result has an exit: nothing may be booked from it")
    x = x if "stale" in x else x.assign(stale=-1)
    x = x.sort_values(["at", "order"], ascending=[True, False], kind="stable")
    row = x.index.to_numpy()
    c = {k: x[k].to_numpy() for k in ("j", "side", "at", "px", "out", "px_out", "at_open", "half_at", "half_px", "dollars", "sector", "fee", "rate", "stale")}
    frozen = np.where(c["stale"] < 0, W.T, c["stale"])
    w_, both = wish(size, x, L), len(set(x["side"])) > 1
    first, last = int(c["at"].min()) - 1 if first is None else first, W.T - 1 if last is None else last
    O, P = W["open"], W["last"]
    begin, stop = np.searchsorted(c["at"], np.arange(W.T)), np.searchsorted(c["at"], np.arange(W.T), side="right")
    cash, held, units, rows = float(equity), np.zeros(0, int), np.zeros(0), []
    n_sec = int(c["sector"].max()) + 1 if len(x) else 1
    past = None
    for s in range(first, last + 1):
        traded = fees = 0.0
        opened = skipped = 0

        def leave(m, px, share=1.0):
            nonlocal cash, traded, fees
            k, u = held[m], units[m] * share
            money = u * px[m]
            fee = np.abs(money) * c["fee"][k]
            cash += float(money.sum() - fee.sum())
            fees += float(fee.sum())
            traded += float(np.abs(money).sum())
            units[m] -= u
            if log is not None:
                log.extend(zip([s] * len(k), row[k].tolist(), (-u).tolist(), px[m].tolist(), ["sold" if share == 1 else "half sold"] * len(k)))
        if len(held):
            m = (c["out"][held] == s) & c["at_open"][held]
            if m.any():
                leave(m, c["px_out"][held])
                held, units = held[~m], units[~m]
        a, b = begin[s], stop[s]
        if b > a and s > 0:
            jj = c["j"][held]
            o = np.where(s < frozen[held], np.asarray(O[s, jj], float), np.nan)
            now = units * np.where(np.isfinite(o), o, P[np.minimum(s, frozen[held]) - 1, jj])
            value = cash + float(now.sum())
            by = np.bincount(c["sector"][held], np.abs(now), minlength=n_sec)
            gross, net, have = float(np.abs(now).sum()), float(now.sum()), set(jj.tolist())
            scale = 1.0
            if size == "fitted":
                if past is None:
                    past = {}
                from_ = max(s - 61, 1)
                ret = lambda q: np.nan_to_num(np.clip(np.asarray(P[from_:s, q], float) / np.asarray(P[from_ - 1:s - 1, q], float) - 1, -.5, .5))
                cur = ret(jj) @ (now / max(value, 1)) if len(jj) else np.zeros(s - from_)
            new, size_of = [], []
            for k in range(a, b):
                j, side, each = int(c["j"][k]), int(c["side"][k]), w_[k] * value
                if j in have or value <= 0:
                    skipped += 1
                    continue
                cap = (L.name if side > 0 else L.short) * value
                room = min(each, cap, L.sector * value - by[c["sector"][k]], L.gross * value - gross, L.day * float(np.nan_to_num(c["dollars"][k])))
                if both:
                    room = min(room, L.net * value - side * net)
                if side > 0 and not both:
                    room = min(room, cash / (1 + c["fee"][k]))
                if size == "fitted" and room > 0:
                    r = ret([j])[:, 0] * side * room / value
                    v1, v0, cov = r.var(), cur.var(), np.cov(r, cur)[0, 1]
                    lim = L.swing ** 2 / SESSIONS
                    if v0 + 2 * cov + v1 > lim:
                        if v0 >= lim:
                            f = 0.0 if cov >= 0 else 1.0
                        else:
                            f = (-cov + np.sqrt(max(cov * cov - v1 * (v0 - lim), 0))) / v1 if v1 > 0 else 0.0
                        room *= float(np.clip(f, 0, 1))
                        r = r * float(np.clip(f, 0, 1))
                    if room >= .25 * each:
                        cur = cur + r
                if room < .25 * each:                                                      # not worth opening
                    skipped += 1
                    continue
                money = side * room
                fee = room * c["fee"][k]
                cash -= money + fee
                fees += fee
                traded += room
                gross, net, by[c["sector"][k]] = gross + room, net + money, by[c["sector"][k]] + room
                value -= fee
                have.add(j)
                new.append(k)
                size_of.append(money / c["px"][k])
                opened += 1
                if log is not None:
                    log.append((s, int(row[k]), money / c["px"][k], float(c["px"][k]), "opened"))
            if new:
                held, units = np.r_[held, new].astype(int), np.r_[units, size_of]
        if len(held):
            m = c["half_at"][held] == s
            if m.any():
                leave(m, c["half_px"][held], .5)
            m = (c["out"][held] == s) & ~c["at_open"][held]
            if m.any():
                leave(m, c["px_out"][held])
                held, units = held[~m], units[~m]
            m = (c["out"][held] >= 0) & (c["out"][held] < s)                              # a proven ending: its last price, known only GONE sessions later
            if (m & (s - c["out"][held] >= E.GONE)).any():
                m &= s - c["out"][held] >= E.GONE
                leave(m, c["px_out"][held])
                held, units = held[~m], units[~m]
        now = units * np.asarray(P[np.minimum(s, frozen[held] - 1), c["j"][held]], float)
        owed = now < 0
        borrowed = float((-now[owed] * c["rate"][held][owed]).sum()) / SESSIONS
        cash -= borrowed
        value = cash + float(now.sum())
        by = np.bincount(c["sector"][held], np.abs(now), minlength=n_sec) if len(held) else np.zeros(1)
        v = max(value, 1e-9)
        rows.append((s, value, float(now[now > 0].sum()) / v, float(now[now < 0].sum()) / v, len(held), opened, skipped, traded, fees, borrowed, float(np.abs(now).max() / v) if len(now) else 0.0, float(by.max() / v), float(now.sum() / v), float(np.abs(now[s >= frozen[held]]).sum() / v)))
        if value <= .05 * equity:
            break
    d = pd.DataFrame(rows, columns=["s", "equity", "long", "short", "held", "opened", "skipped", "traded", "fees", "borrowed", "largest", "sector", "net", "unresolved"])
    return d.assign(date=W.days[d["s"]]).set_index("date")


def measure(d: pd.DataFrame, spy: pd.Series, L: Limits = Limits(), both: bool = False) -> dict | None:
    """What the account did: a year, fall, for its risk, next to the S&P fund held in the same size every day (`same exposure`)."""
    r = d["equity"].pct_change().dropna()
    if len(r) < 60:
        return None
    yrs, m, f = len(r) / SESSIONS, spy.reindex(r.index).fillna(0.0), lambda x: round(float(x), 4)
    e, grow = d["equity"] / d["equity"].iloc[0], lambda x: float((1 + x).prod()) ** (1 / yrs) - 1
    down, beta = np.sqrt((np.minimum(r, 0) ** 2).mean()), float(np.cov(r, m)[0, 1] / m.var())
    was = (d["long"] + d["short"]).shift(1).reindex(r.index)
    tail = r[r <= r.quantile(.05)]
    lim = L.name if d["long"].max() > 0 else L.short
    return {"a_year": f(max(e.iloc[-1], 1e-9) ** (1 / yrs) - 1), "swing": f(r.std() * SESSIONS ** .5), "sharpe": f(r.mean() / r.std() * SESSIONS ** .5) if r.std() > 0 else None, "sortino": f(r.mean() / down * SESSIONS ** .5) if down > 0 else None,
            "fall": f((e / e.cummax() - 1).min()), "tail": f(tail.mean()), "beta": f(beta), "alpha": f((r.mean() - beta * m.mean()) * SESSIONS), "spy": f(grow(m)), "same_exposure": f(grow(m * was)), "exposure": f((d["long"] - d["short"]).mean()),
            "held": f(d["held"].mean()), "turnover": f((d["traded"] / d["equity"]).sum() / yrs), "fees": f(((d["fees"] + d["borrowed"]) / d["equity"]).sum() / yrs), "largest": f(d["largest"].max()), "sector": f(d["sector"].max()),
            "unresolved": f(d["unresolved"].mean()), "unresolved_end": f(d["unresolved"].iloc[-1]), "over_name": f((d["largest"] > lim).mean()), "over_sector": f((d["sector"] > L.sector).mean()), "over_net": f((d["net"].abs() > L.net).mean()) if both else None, "taken": f(d["opened"].sum() / max(d["opened"].sum() + d["skipped"].sum(), 1))}

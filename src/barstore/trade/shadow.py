"""The five frozen momentum accounts of phase 9, followed forward: the same engine that told the past (book/account.py) makes one step an evening from where the account stood, and the evening is written once (trade/commit.py).
  state/DAY.parquet    what every part of every account holds (dollars at the close of DAY), and what was asked for at the next open
  money/DAY.parquet    cash, equity and the few numbers the engine needs to go on
  trades/DAY.parquet   what was bought and sold since the evening before, at which price and cost
Dollars, not shares, are kept: an adjusted price can be rewritten by a later split or dividend, a dollar at a close cannot. The start: the rules ran through the past up to the evening before the first one (`seed`); what they wanted then is bought with cash at the first open.
These accounts are an experiment with frozen rules. They give no orders to anybody and take no place in the accounts of the board."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from barstore.book import account as A
from barstore.trade import commit as C

VERSION, EQUITY, PARTS, SWING, WINDOW = 1, 200_000.0, 63, .15, 126
TABLES = ("state", "money", "trades")
LIM = A.Limits()
BASE = A.Version("momentum", parts=PARTS, both=False, names=50, distinct=True, exact=True, limits=LIM)
INDEX = replace(BASE, name="index", part=.30, limits=replace(LIM, net=2.0))
RULES = {"baseline": ("Momentum, as it was", BASE), "volatility-adjusted": ("Smaller while its own swings are high", BASE), "risk-constrained": ("At most 15% a sector and a beta of 1", replace(BASE, name="risk", limits=replace(LIM, sector=.15), beta=1.0)),
         "index hedge": ("30% of its beta sold short with the S&P 500 fund", INDEX), "matched short": ("The same 30% by a weak stock of the same industry for each buy", INDEX)}


def size(returns: np.ndarray) -> float:
    """The size of the volatility-adjusted account, from the baseline's own last WINDOW daily returns."""
    r = np.asarray(returns, float)[-WINDOW:]
    return 1.0 if len(r) < WINDOW else float(min(1.0, SWING / max(r.std(ddof=1) * 252 ** .5, 1e-9)))


def freeze(name: str, st: dict, M: A.Market, equity: float) -> tuple[pd.DataFrame, dict]:
    """How an account stands, in dollars at the last close of M: (rows part, ticker, value; part -1 is what is held, -2 what was asked for), (one row of money)."""
    c, n = M.close[-1], M.names
    rows = [(-1, n[j], st["units"][j] * c[j], np.nan, 0, 0) for j in np.flatnonzero(st["units"])] + [(-2, n[j], st["goal"][j] * c[j], np.nan, 0, 0) for j in np.flatnonzero(st["goal"])]
    for p, j in zip(*np.nonzero(st["owner"])):
        rows.append((int(p), n[j], st["owner"][p, j] * c[j], st["entry"][j] / c[j], int(st["age"][j]), 0))
    x = pd.DataFrame(rows, columns=["part", "ticker", "value", "entry", "age", "silent"])
    quiet = {n[j]: int(st["silent"][j]) for j in np.flatnonzero(st["units"])}
    x["silent"] = x["ticker"].map(quiet).fillna(0).astype(int)
    return x.assign(account=name), {"account": name, "equity": float(equity), "cash": float(st["cash"]), "dial": float(st["dial"]), "count": int(st["count"]), "call": bool(st["call"])}


def thaw(x: pd.DataFrame, money: dict, M: A.Market, at: int) -> dict:
    """The state account.run() goes on from: the dollars of `x` at the close of session `at` of M, in today's adjusted units."""
    N, pos = len(M.names), {t: i for i, t in enumerate(M.names)}
    if lost := sorted(set(x["ticker"]) - set(pos)):
        raise ValueError(f"no prices for {', '.join(lost[:5])}, which an account holds")
    c, j = M.close[at], x["ticker"].map(pos).to_numpy(int)
    if (bad := ~(c[j] > 0)).any():
        raise ValueError(f"no price of {x['ticker'].to_numpy()[bad][0]} on {M.days[at]}, which an account holds")
    u, p = x["value"].to_numpy(float) / c[j], x["part"].to_numpy(int)
    st = {"units": np.zeros(N), "goal": np.zeros(N), "owner": np.zeros((PARTS, N)), "entry": np.full(N, np.nan), "age": np.zeros(N, int), "silent": np.zeros(N, int), "cash": money["cash"], "dial": money["dial"], "count": int(money["count"]), "call": bool(money["call"])}
    st["units"][j[p == -1]], st["goal"][j[p == -2]], st["silent"][j[p == -1]] = u[p == -1], u[p == -2], x["silent"].to_numpy(int)[p == -1]
    own = p >= 0
    st["owner"][p[own], j[own]] = u[own]
    st["entry"][j[own]], st["age"][j[own]] = x["entry"].to_numpy(float)[own] * c[j[own]], x["age"].to_numpy(int)[own]
    return st


def begin(st: dict, M: A.Market, equity: float) -> dict:
    """The simulated account of the past becomes one that starts tonight: all cash, and at the next open it asks for what the rules want."""
    k = EQUITY / equity
    return st | {"units": np.zeros_like(st["units"]), "goal": st["goal"] * k, "owner": st["owner"] * k, "cash": EQUITY, "call": False, "silent": np.zeros_like(st["silent"])}


def faults(home: Path) -> list[str]:
    out = C.faults(Path(home), TABLES)
    if any(not x.startswith("left behind") for x in out):
        return out
    m, s, t = (C.read(Path(home), k) for k in TABLES[1:2] + TABLES[:1] + TABLES[2:])
    if m is None:
        return out
    if m.duplicated(["account", "as_of"]).any():
        out.append("an evening of a shadow account was written twice")
    for (a, d), g in s[s["part"] == -1].groupby(["account", "as_of"]):
        z = m[(m["account"] == a) & (m["as_of"] == d)].iloc[0]
        if abs(g["value"].sum() + z["cash"] - z["equity"]) > .01:
            out.append(f"{a}, {d}: cash and positions are not its equity")
    for a, g in m.sort_values("as_of").groupby("account"):
        x = t[t["account"] == a] if t is not None else pd.DataFrame(columns=["worth", "fee"])
        paid = float(g["cash"].iloc[0] - x["worth"].sum() - x["fee"].sum() - g["borrowed"].sum() + g["paid_out"].sum())
        if abs(paid - g["cash"].iloc[-1]) > .05:
            out.append(f"{a}: its cash does not follow from its trades")
    return out


def night(home, M: A.Market, pair: np.ndarray | None, seed: dict, as_of: str, stamp: str, late: bool, code: str = "") -> bool:
    """One evening for all five. M ends on as_of and reaches back at least to the evening before (or to the day of the seed). seed: {"as_of", "state": rows, "money": rows, "returns": the baseline's daily returns}. late at the very start: nothing begins, the next evening is tried."""
    home = Path(home)
    with C.only_one(home):
        done = C.log(home)
        if done and done[-1]["as_of"] >= as_of or not done and late:
            return False
        left = C.set_aside(home, TABLES, stamp)
        if bad := faults(home):
            raise C.Broken("the shadow accounts do not add up, so nothing was added: " + "; ".join(bad[:3]))
        new = not done
        was = seed["as_of"] if new else done[-1]["as_of"]
        state, money = (seed["state"], seed["money"]) if new else (C.read(home, "state"), C.read(home, "money"))
        days = list(M.days)
        if was not in days or days[-1] != as_of:
            raise ValueError(f"prices must reach from {was} to {as_of}")
        at, T, rows, cash, trades = days.index(was), len(days), [], [], []
        returns = list(seed["returns"]) + ([] if new else money[(money["account"] == "baseline")].sort_values("as_of")["ret"].tolist()[1:])
        sizes = np.ones(T)
        for name, (_, v) in RULES.items():
            x, m = (z[(z["account"] == name) & (z["as_of"] == was)] for z in (state, money))
            st, log = thaw(x, m.iloc[0].to_dict(), M, at), []
            N = replace(M, dial=sizes) if name == "volatility-adjusted" else replace(M, pair=pair) if name == "matched short" else M
            d = A.run(N, v, first=at + 1, last=T - 1, state=st, log=log) if at + 1 < T else None
            e = float(d["equity"].iloc[-1]) if d is not None else float(m.iloc[0]["equity"])
            before = float(m.iloc[0]["equity"])
            if name == "baseline" and d is not None:                                            # the size follows the baseline, session by session
                r = (d["equity"] / np.r_[before, d["equity"].to_numpy()[:-1]] - 1).tolist()
                sizes[at + 1:] = [size(np.array(returns + r[: i + 1])) for i in range(len(r))]
            borrowed = float(d["borrowed"].sum()) if d is not None else 0.0
            if new:
                st, e, borrowed, log, before = begin(st, M, e), EQUITY, 0.0, [], EQUITY
            s, z = freeze(name, st, M, e)
            worth, fee = sum(q * px for _, _, q, px, _ in log), sum(f for *_, f in log)
            rows.append(s)
            cash.append(z | {"ret": e / before - 1, "borrowed": borrowed, "fees": fee, "paid_out": z["cash"] - (EQUITY if new else float(m.iloc[0]["cash"])) + worth + fee + borrowed, "spy": float(M.raw[-1, -1]), "spy_ret": float(M.close[-1, -1] / M.close[at, -1] - 1),
                             "sessions": 0 if new else T - 1 - at, "version": VERSION})
            trades += [{"account": name, "session": days[s_], "ticker": M.names[j], "worth": q * px, "price": px * M.raw[s_, j] / M.close[s_, j], "fee": f} for s_, j, q, px, f in log]
        cols = ["account", "session", "ticker", "worth", "price", "fee"]
        tables = {"state": pd.concat(rows, ignore_index=True).assign(as_of=as_of), "money": pd.DataFrame(cash).assign(as_of=as_of, late=late), "trades": pd.DataFrame(trades, columns=cols).astype({"worth": float, "price": float, "fee": float}).assign(as_of=as_of)}
        C.write(home, as_of, tables, {"recorded_at": stamp, "late": late, "code": code, "rules": VERSION} | ({"set_aside": left} if left else {}))
        return True


def summary(home) -> dict:
    """For the page: each account since its first evening, next to the S&P 500 fund."""
    m = C.read(Path(home), "money")
    if m is None:
        return {}
    s, out = C.read(Path(home), "state"), {}
    for name, (words, _) in RULES.items():
        g = m[m["account"] == name].sort_values("as_of")
        x = s[(s["account"] == name) & (s["as_of"] == g["as_of"].iloc[-1])]
        h, want, e = x[x["part"] == -1]["value"], x[x["part"] == -2]["value"], g["equity"].to_numpy(float)
        out[name] = {"words": words, "since": g["as_of"].iloc[0], "evenings": len(g), "equity": round(e[-1], 2), "result": round(e[-1] / EQUITY - 1, 5), "spy": round(float((1 + g["spy_ret"].iloc[1:]).prod() - 1), 5), "fall": round(float((e / np.maximum.accumulate(e) - 1).min()), 5), "bought": round(float(h[h > 0].sum() / e[-1]), 4), "sold_short": round(float(h[h < 0].sum() / e[-1]), 4),
                     "next_bought": round(float(want[want > 0].sum() / e[-1]), 4), "next_sold": round(float(want[want < 0].sum() / e[-1]), 4), "names": int((want > 0).sum()), "size": round(float(g["dial"].iloc[-1]), 3), "fees": round(float(g["fees"].sum()), 2), "borrowed": round(float(g["borrowed"].sum()), 2), "version": int(g["version"].iloc[-1])}
    return out


def market(D, W, scores: dict[str, pd.DataFrame], facts: pd.DataFrame, back: int = 60) -> A.Market:
    """The last `back` sessions of the evening's own prices as book/account.load() would make them. scores: session -> index ticker with momentum, beta, si, as written down that evening; only those sessions decide anything. facts: index ticker, sector. D ends on the evening."""
    from barstore.trade.rules import GONE
    cut = slice(D.T - back, D.T)
    real = D.o.notna() & D.c.notna()
    c = D.c.where(real).iloc[cut]
    jump = np.diff(np.asarray(W["doubted"])[: D.T + 1], axis=0)[cut] != 0                     # a day whose price cannot be trusted moves nothing
    full = c.ffill()
    step = (full / full.shift(1)).where(full.shift(1).notna(), 1.0).mask(jump, 1.0)
    chain = (step.cumprod() * full.bfill().iloc[0]).where(full.notna())
    o = D.o.where(real).iloc[cut] / c * chain
    raw = D.raw.where(real).iloc[cut].ffill()
    dollars = (D.raw * D.v).where(real).iloc[D.T - back - 20: D.T].rolling(20, min_periods=10).median().ffill(limit=5).iloc[-back:]
    swing = D.c.where(real).iloc[D.T - back - 22: D.T].pct_change(fill_method=None).clip(-.5, 1).rolling(21, min_periods=10).std().ffill(limit=5).iloc[-back:]
    fund = D.spy_bars
    spy = {k: pd.Series(np.asarray(fund[k], float).ravel()).iloc[-back:].to_numpy() for k in ("open", "close")}
    ratio = pd.Series(np.asarray(D.spy, float)).iloc[-back:].to_numpy() / spy["close"]
    side = lambda x, y: np.column_stack([x.to_numpy("float64"), y])
    days, cols = [str(d) for d in D.I[cut]], list(D.cols)
    wide = lambda k: np.vstack([scores[d][k].reindex(cols).to_numpy("float32") if d in scores else np.full(len(cols), np.nan, "float32") for d in days])
    ends, lost = np.asarray(W["ends"]), np.asarray(W["lost"])
    settle = np.where((D.T - 1 - ends >= GONE) & ~lost, ends - (D.T - back) + GONE, back)
    n = len(cols)
    sec = pd.factorize(facts["sector"].reindex(cols).fillna("Unknown"), sort=True)[0]
    return A.Market(np.array(days), np.array([*cols, "SPY"], object), side(o, spy["open"] * ratio), side(chain, spy["close"] * ratio), side(raw, spy["close"]), side(dollars, np.full(back, 3e10)), side(swing, pd.Series(spy["close"] * ratio).pct_change().rolling(21, min_periods=5).std().bfill().to_numpy()),
                    np.column_stack([wide("si"), np.full(back, .01)]), np.append(settle, back), wide("momentum"), np.zeros(n, int), wide("beta"), group=sec)


def partners(M: A.Market, industry: np.ndarray, cap: np.ndarray, k: int = 3) -> np.ndarray:
    """For the last session of M, for each stock the weak stocks of its industry (or sector) to sell against it, as scripts/run_phase9.py partners() did for the past."""
    from barstore.lab import execution as X
    out = np.full((len(M.close), M.score.shape[1], k), -1, "int32")
    x, beta, dollars, share = M.score[-1], M.beta[-1], M.dollars[-1, :-1], M.short[-1, :-1]
    ok = np.isfinite(x)
    place = pd.Series(np.where(ok, x, np.nan)).rank(pct=True).to_numpy()
    ind, names = pd.factorize(pd.Series(industry).fillna(""))
    none = list(names).index("") if "" in names else -1
    n = np.bincount(ind[ok], minlength=len(names))
    can = ok & (place <= 1 / 3) & (dollars >= 50e6) & np.isfinite(cap) & np.isfinite(beta) & (X.availability(share, dollars) == X.EASY) & (np.nan_to_num(share, nan=1) < .10)
    for i in np.argsort(-np.where(ok & (dollars >= LIM.dollars), x, -np.inf), kind="stable")[:150]:
        if not (np.isfinite(cap[i]) and np.isfinite(beta[i]) and ok[i]):
            continue
        own = ind == ind[i] if ind[i] != none and n[ind[i]] >= 5 else M.group == M.group[i]
        c = np.flatnonzero(can & own & (cap >= cap[i] / 3) & (cap <= cap[i] * 3) & (np.abs(beta - beta[i]) <= .5))
        out[-1, i, : min(len(c), k)] = c[np.lexsort((c, x[c]))][:k]
    return out

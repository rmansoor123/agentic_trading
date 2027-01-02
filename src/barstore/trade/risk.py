"""What the simulated accounts carry, what could hurt them, what a new opportunity would change, and where their result came from. Nothing here decides an order: trade/ledger.py does, by its own written limits.
Positions are signed dollars. Everything is measured with prices known at the close of the evening."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from barstore.book import account as A
from barstore.trade import commit as C, portfolio as PF

BACK, YEAR, GAP = 126, 252, 3.0                          # sessions for swings and correlation; a gap is this many daily swings against a position
MOST = {"volatility": .15, "beta": 1.0, "sector": .25, "alike": .60}          # a position beyond one of these does not suit the account: expected swing a year and sector as in trade/portfolio.py, beta as in phase 9, average correlation with what is held
LESS = {"S&P 500 falls 10%": -.10, "S&P 500 falls 20%": -.20}
SELLOFFS = {"autumn 2018": ("2018-09-20", "2018-12-24"), "virus 2020": ("2020-02-19", "2020-03-23"), "bear market 2022": ("2022-01-03", "2022-10-12"), "August 2024": ("2024-07-16", "2024-08-05"), "spring 2025": ("2025-02-19", "2025-04-08")}


def moves(c: pd.DataFrame, spy: pd.Series) -> tuple[pd.DataFrame, pd.Series, pd.Series]:
    """(daily moves of the last BACK sessions, of the fund, beta of each stock over the last year, drawn a third of the way to 1)."""
    spy = pd.Series(np.asarray(spy, float), c.index)
    r, m = c.tail(YEAR + 1).pct_change(fill_method=None).iloc[1:].clip(-.5, 1), spy.tail(YEAR + 1).pct_change().iloc[1:]
    ok = r.notna()
    mm = ok.mul(m, axis=0).where(ok)
    beta = ((r - r.mean()) * (mm - mm.mean())).sum() / ((mm - mm.mean()) ** 2).sum()
    beta = (2 / 3 * beta.where(ok.sum() >= 60) + 1 / 3).fillna(1.0).clip(-1, 3)
    return r.tail(BACK), m.tail(BACK), beta


def positions(held: pd.DataFrame, orders: pd.DataFrame, facts: pd.DataFrame) -> pd.DataFrame:
    """What an account holds and what it has asked for at the next open, one row a stock: ticker, value, waiting (the part not bought yet). held: ticker, side, value (signed), kind; orders: ticker, side, shares, price. facts: index ticker, with sector, industry, dollars, vol_21, report (sessions)."""
    sign = lambda x: np.where(x["side"] == "buy", 1.0, -1.0)
    a = pd.DataFrame({"ticker": held["ticker"], "value": held["value"].astype(float), "waiting": 0.0, "kind": held["kind"]}) if len(held) else pd.DataFrame(columns=["ticker", "value", "waiting", "kind"])
    b = pd.DataFrame({"ticker": orders["ticker"], "value": (v := sign(orders) * orders["shares"].astype(float) * orders["price"].astype(float)), "waiting": v, "kind": "asked"}) if len(orders) else a.iloc[:0]
    x = pd.concat([v for v in (a, b) if len(v)], ignore_index=True) if len(a) or len(b) else a
    x = x.groupby("ticker", as_index=False).agg(value=("value", "sum"), waiting=("waiting", "sum"), kind=("kind", "first"))
    return x.join(facts, on="ticker")


def _cov(x: pd.DataFrame, r: pd.DataFrame) -> np.ndarray:
    """Covariance of the held stocks a day: pairwise, drawn a fifth of the way to no correlation, because 126 days say little about many pairs."""
    z = r.reindex(columns=x["ticker"])
    s = z.std().fillna(pd.Series(x["vol_21"].to_numpy(float), x["ticker"])).fillna(.03).to_numpy()
    k = z.corr(min_periods=60).fillna(.3).to_numpy(copy=True) * .8
    np.fill_diagonal(k, 1.0)
    return k * np.outer(s, s)


def look(x: pd.DataFrame, equity: float, r: pd.DataFrame, m: pd.Series, beta: pd.Series, past: pd.DataFrame | None = None, places: pd.DataFrame | None = None) -> dict:
    """The risk of one account. x: positions(). past: moves of each stock in the sell-offs (index ticker). places: momentum, size, swings of each stock, 0 to 1."""
    if x.empty or equity <= 0:
        return {"positions": 0, "equity": round(float(equity), 2), "gross": 0.0, "net": 0.0}
    v, w = x["value"].to_numpy(float), x["value"].to_numpy(float) / equity
    b = beta.reindex(x["ticker"]).fillna(1.0).to_numpy()
    cov = _cov(x, r)
    alone = np.abs(w) * np.sqrt(np.diag(cov))
    day = float(np.sqrt(max(w @ cov @ w, 0)))
    daily = (r.reindex(columns=x["ticker"]).fillna(0.0).to_numpy() * w).sum(1)
    path = np.cumprod(1 + daily)
    by = lambda c: (pd.Series(np.abs(w)).groupby(x[c].fillna("Unknown").to_numpy()).sum().sort_values(ascending=False))
    part = w * (cov @ w) / max(day ** 2, 1e-12)                                     # each position's share of the variance
    top = np.argsort(-part, kind="stable")[:5]
    days = np.abs(v) / np.maximum(A.SHARE_OF_DAY * x["dollars"].to_numpy(float), 1)
    swing = np.nan_to_num(x["vol_21"].to_numpy(float), nan=.03)
    k = cov / np.outer(np.sqrt(np.diag(cov)), np.sqrt(np.diag(cov)))
    off = ~np.eye(len(w), dtype=bool)
    pairs = np.outer(np.abs(w), np.abs(w)) * off
    same = np.sign(np.outer(w, w)) * k
    f = lambda a, n=4: round(float(a), n)
    out = {"positions": len(x), "waiting": int((x["waiting"] != 0).sum()), "equity": f(equity, 2), "gross": f(np.abs(w).sum()), "net": f(w.sum()), "bought": f(w[w > 0].sum()), "sold_short": f(w[w < 0].sum()), "cash": f(1 - w[w > 0].sum()), "beta": f((w * b).sum(), 3),
           "volatility": f(day * YEAR ** .5), "alone": f(alone.sum() * YEAR ** .5), "bets": f((alone.sum() / day) ** 2 if day > 0 else 0, 1), "alike": f((same * pairs).sum() / pairs.sum(), 3) if pairs.sum() else None,
           "worst_day": f(daily.min()), "worst_fall": f((path / np.maximum.accumulate(path) - 1).min()),
           "sectors": [[n, f(s)] for n, s in by("sector").head(4).items()], "industries": [[n, f(s)] for n, s in by("industry").head(4).items()], "largest": f(np.abs(w).max()),
           "drives": [{"ticker": x["ticker"].iloc[i], "share": f(part[i], 3)} for i in top], "days_to_sell": f(days.max(), 2), "slow": int((days > 1).sum()),
           "reports": int((x["report"] <= 5).sum()) if "report" in x else None, "stale": int(x["kind"].eq("stale").sum()), "unresolved": int(x["kind"].eq("unresolved").sum())}
    if places is not None:
        q = places.reindex(x["ticker"]).fillna(.5)
        out["leans"] = {c: f((w * (q[c].to_numpy() - .5) * 2).sum(), 3) for c in places}
    stress = {n: f((w * b).sum() * z) for n, z in LESS.items()}
    sec = by("sector").index[0]
    own = (x["sector"].fillna("Unknown") == sec).to_numpy()
    stress[f"{sec} loses 15% against the market"] = f(-.15 * abs(w[own].sum()))
    if places is not None:
        q = places["momentum"].reindex(x["ticker"]).fillna(.5).to_numpy()
        stress["Strong stocks lose 10%, weak ones gain 10%"] = f(-(w * (q - .5) * 2).sum() * .10)
    if (w < 0).any():
        stress["Every short rises 25%"] = f(.25 * w[w < 0].sum())
    stress["The five largest open three swings against us"] = f(-np.sort(np.abs(w) * swing * GAP)[::-1][:5].sum())
    stress["All move together, a day of three swings"] = f(-GAP * alone.sum())
    out["stress"] = [{"what": n, "result": z} for n, z in stress.items()]
    if past is not None:
        h = []
        for n in SELLOFFS:
            z = past[n].reindex(x["ticker"]).to_numpy(float)
            known = np.isfinite(z)
            h.append({"what": n, "result": f((w * np.where(known, z, b * past.loc["SPY", n])).sum()), "spy": f(past.loc["SPY", n]), "known": f((np.abs(w) * known).sum() / np.abs(w).sum(), 2)})      # a stock that was not there falls with its beta
        out["replay"] = h
    return out


def fit(t: str, side: int, value: float, sector: str | None, vol: float, x: pd.DataFrame, equity: float, r: pd.DataFrame, beta: pd.Series, now: dict) -> dict:
    """What a position of `value` dollars in t would change in this account, and whether it suits it: {suits, why, volatility, adds, alike, sector, beta}."""
    f = lambda a, n=4: round(float(a), n)
    have = x[x["ticker"] == t]["value"].sum() if len(x) else 0.0
    add = side * value / equity
    w = x["value"].to_numpy(float) / equity if len(x) else np.zeros(0)
    a, own = r[t] if t in r else pd.Series(np.nan, r.index), (r.reindex(columns=x["ticker"]).fillna(0.0).to_numpy() * w).sum(1) if len(x) else np.zeros(len(r))
    s = float(a.std()) if a.notna().sum() >= 60 else vol
    k = float(np.corrcoef(a.fillna(0.0), own)[0, 1]) if len(x) and own.std() > 0 and a.notna().sum() >= 60 else 0.0
    day = now.get("volatility", 0.0) / YEAR ** .5
    after = float(np.sqrt(max(day ** 2 + (add * s) ** 2 + 2 * k * day * add * s, 0))) * YEAR ** .5
    sec = (x.loc[x["sector"].eq(sector), "value"].abs().sum() / equity if len(x) else 0.0) + abs(add)
    b = now.get("beta", 0.0) + add * float(beta.get(t, 1.0))
    out = {"volatility": f(after), "adds": f(after - now.get("volatility", 0.0)), "alike": f(k * np.sign(add), 2), "sector": f(sec), "beta": f(b, 2), "size": f(abs(add))}
    why = []
    if have:
        why.append("It is already in this account or asked for")
    if after > MOST["volatility"] and after > now.get("volatility", 0.0):
        why.append(f"The account would be expected to swing {after:.0%} a year; {MOST['volatility']:.0%} is the limit")
    if sec > MOST["sector"] + 1e-9:
        why.append(f"{sector or 'Its sector'} would be {sec:.0%} of the account; {MOST['sector']:.0%} is the limit")
    if abs(b) > MOST["beta"] and abs(b) > abs(now.get("beta", 0.0)):
        why.append(f"The account would move {abs(b):.2f} times the market; {MOST['beta']:.0f} is the limit")
    if k * np.sign(add) > MOST["alike"] and len(x) >= 5:
        why.append(f"It moves like what is held already (correlation {k * np.sign(add):.2f})")
    return out | {"suits": not why, "why": why}


def explain(equity: pd.DataFrame, held: pd.DataFrame, c: pd.DataFrame, spy: pd.Series, beta: pd.Series, sector: pd.Series) -> dict | None:
    """Where the result of one account came from since it began, in dollars: market, sector, stock (of what was held overnight, from close to close), entries and exits (the rest: bought or sold during the day, price corrections), costs, borrowing. Adds up to the change of equity.
    equity, held: rows of this account from the book; held has known_on, ticker, value (signed). Only evenings that were written down are used."""
    q = equity.sort_values("session").drop_duplicates("session", keep="last").set_index("session")
    if len(q) < 2:
        return None
    last, spy = c.ffill(), pd.Series(np.asarray(spy, float), c.index)
    r, m = last.pct_change(fill_method=None), spy.pct_change()
    sec = sector.reindex(c.columns).fillna("Unknown")
    out = dict.fromkeys(("market", "sector", "stock", "trades", "costs", "borrowing"), 0.0)
    days = list(q.index)
    written = set(equity["known_on"])
    for a, b in zip(days[:-1], days[1:]):
        gain = float(q.loc[b, "equity"] - q.loc[a, "equity"])
        fee, rent = float(q.loc[b, "fees"] - q.loc[a, "fees"]), float(q.loc[b, "borrowed"] - q.loc[a, "borrowed"])
        x = held[(held["known_on"] == a) & held["ticker"].isin(c.columns)] if a in written else held.iloc[:0]
        mk = st = own = 0.0
        if len(x) and b in r.index:
            day = r.loc[b]
            avg = day.groupby(sec).mean()
            bs = beta.reindex(c.columns).fillna(1.0).groupby(sec).mean()
            v, bt, g = x["value"].to_numpy(float), beta.reindex(x["ticker"]).fillna(1.0).to_numpy(), day.reindex(x["ticker"]).fillna(0.0).to_numpy()
            s = sec.reindex(x["ticker"])
            mk, all_ = float((v * bt).sum() * m.loc[b]), float((v * g).sum())
            st = float((v * (avg.reindex(s).fillna(m.loc[b]).to_numpy() - bs.reindex(s).fillna(1.0).to_numpy() * m.loc[b])).sum())
            own = all_ - mk - st
        for k, z in (("market", mk), ("sector", st), ("stock", own), ("costs", -fee), ("borrowing", -rent), ("trades", gain - mk - st - own + fee + rent)):
            out[k] += z
    return {k: round(v, 2) for k, v in out.items()} | {"all": round(float(q["equity"].iloc[-1] - q["equity"].iloc[0]), 2), "sessions": len(q) - 1}


def past_moves(bars: str | Path) -> pd.DataFrame:
    """Each stock's move in each sell-off (close to close), NaN where it was not traded on both days. A fixed past: built once by scripts/build_stress.py."""
    need = sorted({d for p in SELLOFFS.values() for d in p})
    b = pd.read_parquet(bars, columns=["ticker", "date", "close"], filters=[("date", "in", need)])
    w = b.assign(date=b["date"].astype(str)).pivot_table(index="ticker", columns="date", values="close", aggfunc="last")
    return pd.DataFrame({n: (w[b_] / w[a] - 1).where(lambda z: (z > -.97) & (z < 3)) for n, (a, b_) in SELLOFFS.items()})

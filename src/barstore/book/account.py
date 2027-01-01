"""The Daily Book as a real account: cash, whole shares, orders, costs, borrowing, halts. Rules fixed on 2027-01-01 before any result (docs/research/2027-01-01-phase-4-rules.md, part C).

Decided at the close of a session, filled at the open of the next one (`delay` later if asked). An order that cannot be filled (no open, or over 1% of the usual daily dollars) waits for the next session until it is done or a new
decision replaces it. Long and short: each side is worth the equity, the S&P fund takes out the market's part, and everything together is at most twice the equity. Buys only: the long side alone.
Nothing after the decision is read when the decision is made. Prices are adjusted for splits and dividends, so a dividend is earned by longs and paid by shorts; shares are whole at the price of their day."""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from barstore.lab import engine as E

NAMES, KEEP, CLIP, SESSIONS = 100, 0.30, (0.5, 2.0), 252
GROSS, SHARE_OF_DAY, IMPACT, DRIFT = 2.0, 0.01, 0.1, 2.0             # most gross value in equities; largest order as a share of a day's dollars; market impact; a kept name is cut back once it is twice its size
BORROW = ((0.30, 0.15), (0.15, 0.05))                                 # from this share of the stock sold short, a year
BORROW_SMALL, BORROW_USUAL = 0.03, 0.01


@dataclass(frozen=True)
class Version:
    name: str
    every: int = 1                                                    # sessions between decisions
    keep: bool = False                                                # a name stays while it is among the best 30% of its sector
    parts: int = 1                                                    # the book is split into this many parts, one renewed each day
    smooth: int = 0                                                   # half-life of the score's average, in sessions
    liquid: float = 0.0                                               # only names that trade this much a day
    both: bool = True                                                 # long and short with hedge, or buys only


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
    last: np.ndarray                                                  # last session with a price
    score: np.ndarray
    sector: np.ndarray
    beta: np.ndarray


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


def smoothed(score: np.ndarray, half: int) -> np.ndarray:
    return pd.DataFrame(score).ewm(halflife=half, min_periods=1, ignore_na=True).mean().where(np.isfinite(score)).to_numpy("float32")


def borrow_rate(short: np.ndarray, dollars: np.ndarray) -> np.ndarray:
    """What borrowing a stock costs a year: assumptions, not quotes."""
    r = np.where(np.nan_to_num(dollars) < 20e6, BORROW_SMALL, BORROW_USUAL)
    for least, rate in reversed(BORROW):
        r = np.where(np.nan_to_num(short) >= least, np.maximum(r, rate), r)
    return r


def run(M: Market, v: Version, equity: float = 200_000.0, times: float = 1.0, delay: int = 0, first: int = 0, last: int | None = None, log: list | None = None) -> pd.DataFrame:
    """One row a session: equity, cash, long, short, hedge, held, traded, orders, waiting (orders not filled), fees, borrowed (cost), largest (name, share of equity), sector (largest gross share), at the close.
    `times`: costs and borrowing multiplied (0: none). `log` collects (session, name, shares in adjusted units, price, cost)."""
    T, N = M.close.shape
    last, S = T - 1 if last is None else last, N - 1
    score = smoothed(M.score, v.smooth) if v.smooth else M.score
    units, goal, cash = np.zeros(N), np.zeros(N), float(equity)
    owner = np.zeros((v.parts, N)) if v.parts > 1 else None              # staggered: what each part holds
    queue: list[tuple[int, np.ndarray]] = []
    rows, value, size = [], float(equity), NAMES
    close = np.nan_to_num(M.close)                                    # a stock that is not listed yet has no price and is worth nothing here
    for s in range(first, last + 1):
        O, C = M.open[s], close[s]
        before = close[s - 1] if s else C
        fees = traded = borrowed = 0.0
        orders = waiting = 0
        gone = np.flatnonzero((units != 0) & (M.last < s) & (M.last < T - E.GONE))      # left the exchange: settled at the last price
        if len(gone):
            cash += float((units[gone] * before[gone]).sum())
            units[gone] = goal[gone] = 0.0
            if owner is not None:
                owner[:, gone] = 0.0
        while queue and queue[0][0] <= s:
            goal = queue.pop(0)[1].copy()
            goal[M.last < s] = 0.0
        want = goal - units
        k = np.flatnonzero(np.abs(want * before) > 1.0)                  # less than a dollar is rounding
        if len(k):
            can = np.isfinite(O[k]) & (O[k] > 0)
            waiting += int((~can).sum())
            k = k[can]
            most = SHARE_OF_DAY * np.nan_to_num(M.dollars[s - 1, k] if s else M.dollars[s, k])
            most[k == S] = np.inf
            worth = want[k] * O[k]
            part = np.minimum(1.0, most / np.maximum(np.abs(worth), 1e-9))
            waiting += int((part < 1).sum())
            q = want[k] * part
            worth = q * O[k]
            usual = np.maximum(np.nan_to_num(M.dollars[s - 1, k] if s else M.dollars[s, k]), 1e5)      # unknown trading: nothing can be ordered, see `most`
            fee = times * np.abs(worth) * (E.costs(usual) + IMPACT * np.nan_to_num(M.swing[max(s - 1, 0), k], nan=.03) * np.sqrt(np.abs(worth) / usual))
            units[k] += q
            cash -= float(worth.sum() + fee.sum())
            fees, traded, orders = float(fee.sum()), float(np.abs(worth).sum()), int((np.abs(worth) > 0).sum())
            if log is not None:
                log.extend(zip([s] * len(k), k.tolist(), q.tolist(), O[k].tolist(), fee.tolist()))
        held = units * C
        down = held < 0
        if down.any() and times:
            borrowed = times * float((-held[down] * borrow_rate(M.short[s, down], M.dollars[s, down])).sum()) / SESSIONS
            cash -= borrowed
        value = cash + float(held.sum())
        g, st = np.abs(held[:S]), held[:S]
        by = np.bincount(M.sector, g, minlength=int(M.sector.max()) + 1)
        rows.append((s, value, cash, float(st[st > 0].sum()), float(st[st < 0].sum()), float(held[S]), int((st > 0).sum()), int((st < 0).sum()), traded, orders, waiting, fees, borrowed, float(g.max() / value), float(by.max() / value)))
        if value <= 0.05 * equity:
            break                                                       # wiped out
        if s >= last or (owner is None and (s - first) % v.every):
            continue
        # the decision at this close
        x = score[s].copy()
        x[~(C[:S] > 0)] = np.nan
        if v.liquid:
            x[~(M.dollars[s, :S] >= v.liquid)] = np.nan
        if not np.isfinite(x).any():
            continue
        whole = lambda d, j: np.floor(d / M.raw[s, j] + 1e-9) * M.raw[s, j] / C[j]            # dollars -> whole shares at today's traded price, in adjusted units
        new = np.zeros(N)
        if owner is None:
            a, b = choose(x, M.sector, size, *((units[:S] > 0, units[:S] < 0) if v.keep else (None, None)))
            for side, j, n in ((1, a, len(a)), (-1, b if v.both else b[:0], len(b))):
                each = value / max(n, 1)
                now = side * units[j] * C[j]
                stay = (now > 0) & (now <= DRIFT * each) if v.keep else np.zeros(len(j), bool)
                new[j] = side * np.where(stay, side * units[j], whole(each, j))
        else:
            p = (s - first) % v.parts
            n = max(size // v.parts, 5)
            a, b = choose(x, M.sector, n)
            mine = np.zeros(N)
            for side, j in ((1, a), (-1, b if v.both else b[:0])):
                mine[j] = side * whole(value / v.parts / max(len(j), 1), j)
            owner[p] = mine
            new = owner.sum(0)
        if v.both:
            beta = np.clip(np.where(np.isfinite(M.beta[s]), M.beta[s], 1.0), -1, 3)
            new[S] = -float((new[:S] * C[:S] * beta).sum()) / C[S]
        size_of = float(np.abs(new * C).sum())
        most = (GROSS if v.both else 1.0) * value
        if size_of > most:                                             # never more than the account may carry
            new *= most / size_of
            if owner is not None:
                owner *= most / size_of
        queue.append((s + 1 + delay, new))
    out = pd.DataFrame(rows, columns=["s", "equity", "cash", "long", "short", "hedge", "longs", "shorts", "traded", "orders", "waiting", "fees", "borrowed", "largest", "sector"])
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
           "largest": f(d["largest"].quantile(.99)), "sector": f(d["sector"].mean()), "gross": f(((d["long"] - d["short"] + d["hedge"].abs()) / d["equity"]).mean()), "waiting": f(d["waiting"].sum() / max(d["orders"].sum(), 1))}
    if average is not None:
        out["average_a_year"] = f(grow(average.reindex(r.index).fillna(0.0)))
    return out


def shuffled(M: Market, seed: int) -> Market:
    """The same market with scores that belong to other stocks: what the trading alone does."""
    k = np.random.default_rng(seed).permutation(M.score.shape[1])
    return replace(M, score=np.where(np.isfinite(M.score), M.score[:, k], np.nan).astype("float32"))


def load(src: str, scores: pd.DataFrame, short: pd.DataFrame | None = None, start: str | None = None) -> Market:
    """scores: date, ticker, sector, beta, score. short: date (known from), ticker, share of the stock sold short."""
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
    step = (full / full.shift(1)).clip(*CLIP).where(full.shift(1).notna(), 1.0)                # a day's move beyond halving or doubling is a wrong price more often than a real one
    chain = step.cumprod() * full.bfill().iloc[0]
    chain = chain.where(full.notna())
    o = o / c * chain                                                                          # the open keeps its place against its close
    dollars = (raw * w["volume"][cols]).rolling(20, min_periods=10).median().ffill(limit=5)
    swing = c.pct_change(fill_method=None).clip(-.5, 1).rolling(21, min_periods=10).std().ffill(limit=5)
    last = np.where(c.notna().any(), c.shape[0] - 1 - c.notna().to_numpy()[::-1].argmax(0), -1) - len(early)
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
    return Market(np.array(lead), np.array(cols, object), cut(o), cut(chain), cut(raw.ffill()), cut(dollars), cut(swing), si, last, wide(scores["score"]), pd.factorize(sec, sort=True)[0], wide(scores["beta"]))

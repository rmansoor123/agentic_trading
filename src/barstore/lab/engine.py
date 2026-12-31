"""The strategy test engine asked for in docs/research/2026-12-30-user-testing-feedback.md. It turns signals into trades that could have been made, trade by trade.
A signal is known at the close of its day; nothing is bought before the next session. Prices are dates x stocks arrays. A bar that touches stop and target counts as the stop; a gap past a
level fills at the open. Its 14 checks are in tests/test_lab_engine.py; no result may be quoted from a version that fails one."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

ENTRIES = ("open", "close", "break", "limit")
COST = 0.001                                              # paid each way when nothing better is known
# Assumptions, not measurements, for an account of up to a few hundred thousand dollars. Each way: half the spread, slippage at the open or on a stop, fees.
LIQUID = ((200e6, 0.0004, 0.0003), (50e6, 0.0007, 0.0005), (0.0, 0.0012, 0.0010))        # dollars a day at least, half spread, slippage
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


def simulate(w: dict, signal: np.ndarray, side: int, entry: str = "open", out: Exit = Exit(), cost: float | np.ndarray = COST, wait: int = 3, rank: np.ndarray | None = None, borrow: float = 0.0) -> pd.DataFrame:
    """One row a trade. `cost`: one way, one number or dates x stocks (read at the signal). `borrow`: a year, paid by shorts for the sessions held. `w`: open, high, low, close, atr. entry: "open" or "close" of the next session; "break": the signal day's high (low for shorts) is passed within `wait` sessions;
    "limit": price comes back half an average range within `wait` sessions. A stock already held is not bought again, unless it is
    sold at that same open, as in a monthly renewal. Trades without enough later sessions to finish are left out; a stock that stops trading is closed at its last price."""
    if entry not in ENTRIES or side not in (1, -1):
        raise ValueError(f"unknown entry or side: {entry}, {side}")
    O, H, L, C, A = (np.asarray(w[k], float) for k in ("open", "high", "low", "close", "atr"))
    t, j = np.nonzero(signal)
    look = wait if entry in ("break", "limit") else 1
    keep = t + look + out.days < len(C)
    t, j = t[keep], j[keep]
    e, at = np.full(len(t), np.nan), np.zeros(len(t), int)
    if entry in ("open", "close"):
        e, at = (O if entry == "open" else C)[t + 1, j].copy(), t + 1
    else:
        level = (H if side > 0 else L)[t, j] if entry == "break" else C[t, j] - side * 0.5 * A[t, j]
        for d in range(1, wait + 1):
            o, h, l = O[t + d, j], H[t + d, j], L[t + d, j]
            up = (side > 0) == (entry == "break")              # the order fills when price rises to it
            hit = np.isnan(e) & ((h >= level) if up else (l <= level)) & np.isfinite(o)
            e[hit], at[hit] = (np.maximum(o, level) if up else np.minimum(o, level))[hit], t[hit] + d
    r = A[t, j]
    good = np.isfinite(e) & (e > 0) & (np.isfinite(r) & (r > 0) if (out.stop or out.trail) else True)
    if out.stop_at is not None:                                # a stop that is missing, or already passed when the order fills, is no trade
        good &= side * (e - out.stop_at[t, j]) > 0
    t, j, e, at, r = t[good], j[good], e[good], at[good], r[good]
    n = len(t)
    far = out.stop * r if out.stop else side * (e - out.stop_at[t, j]) if out.stop_at is not None else np.full(n, np.nan)      # what one share risks
    line = np.where(np.isfinite(far), e - side * far, -side * np.inf)
    goal = np.where(np.isfinite(far), e + side * (out.target or np.nan) * far, side * np.inf) if out.target else np.full(n, side * np.inf)
    px, end, how = np.full(n, np.nan), at + out.days, np.full(n, "time", dtype=object)
    best, last, last_at = e.copy(), e.copy(), at.copy()
    good_move, bad_move = np.zeros(n), np.zeros(n)
    live, broken = np.ones(n, bool), np.zeros(n, bool)
    turn = np.asarray(out.rotate)[t] if out.rotate is not None else np.full(n, -1)
    for d in range(0, out.days + 1):
        i = at + d
        o, h, l, c = O[i, j], H[i, j], L[i, j], C[i, j]
        seen = live & np.isfinite(c)
        if d == 0 and entry == "close":
            continue
        renew = d > 0 and (i >= turn) & (turn >= 0)
        q = seen & (broken | renew) & np.isfinite(o)           # the idea broke at an earlier close, or the list is renewed
        px[q], end[q], how[q] = o[q], i[q], np.where(broken, "broken", "renewed")[q]
        live &= ~q
        seen &= ~q
        against, favour = (l, h) if side > 0 else (h, l)
        gap = side * (o - line) <= 0 if d else np.zeros(n, bool)
        hit = seen & (side * (against - line) <= 0)
        px[hit], end[hit], how[hit] = np.where(gap, o, line)[hit], i[hit], "stop"
        won = seen & ~hit & (side * (favour - goal) >= 0) & (d > 0 or entry == "open")
        px[won], end[won], how[won] = np.where((side * (o - goal) >= 0) & (d > 0), o, goal)[won], i[won], "target"
        m = seen & ~hit
        good_move[m] = np.maximum(good_move, side * (favour / e - 1))[m]
        bad_move[seen] = np.minimum(bad_move, side * (np.where(hit, px, against) / e - 1))[seen]
        live &= ~(hit | won)
        s = seen & live
        last[s], last_at[s] = c[s], i[s]
        if out.trail:
            best[s] = np.where(side * (c - best) > 0, c, best)[s]
            tight = best - side * out.trail * r
            line[s] = np.where(side * (tight - line) > 0, tight, line)[s]
        if out.leave is not None:
            broken[s] = out.leave[i, j][s]
    stopped = live & (last_at < at + out.days)                 # no price on the last day
    px[live], end[live] = last[live], last_at[live]
    how[stopped] = "stopped trading"
    z = pd.DataFrame({"t": t, "j": j, "enter": at, "leave": end, "paid": e, "got": px, "gross": side * (px / e - 1), "best": good_move, "worst": bad_move, "how": how})
    z["cost"] = 2 * (cost if np.isscalar(cost) else np.asarray(cost)[t, j]) + (borrow * (z["leave"] - z["enter"]) / 252 if side < 0 else 0.0)
    z["net"] = z["gross"] - z["cost"]
    z["risk"] = far / e
    if rank is not None:
        z["rank"] = np.asarray(rank, float)[t, j]
    return one_at_a_time(z)


AT_OPEN = ("broken", "renewed")


def one_at_a_time(z: pd.DataFrame) -> pd.DataFrame:
    z = z.sort_values(["j", "enter", "t"], kind="stable")
    keep, stock, until = np.zeros(len(z), bool), -1, -1
    for k, (j, a, b, h) in enumerate(zip(z["j"].to_numpy(), z["enter"].to_numpy(), z["leave"].to_numpy(), z["how"].to_numpy())):
        if j != stock or a >= until:
            keep[k], stock, until = True, j, b + (h not in AT_OPEN)
    return z[keep].sort_values(["enter", "j"], kind="stable").reset_index(drop=True)


def against_average(z: pd.DataFrame, w: dict, eligible: np.ndarray, side: int, entry: str = "open") -> pd.Series:
    """What the average eligible stock made over exactly the same sessions, held not rebalanced, bought at the same time of day. Eligible as known at the signal's close."""
    first, C, seen = np.asarray(w["open" if entry == "open" else "close"], float), pd.DataFrame(np.asarray(w["close"], float)).ffill().to_numpy(), {}
    out = np.empty(len(z))
    for k, (a, b) in enumerate(zip(z["enter"].to_numpy(), z["leave"].to_numpy())):
        if (a, b) not in seen:
            ok = eligible[a - 1] & np.isfinite(first[a]) & (first[a] > 0)
            seen[a, b] = float(np.mean(C[b, ok] / first[a, ok] - 1)) if ok.any() else np.nan
        out[k] = side * seen[a, b]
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
    Each trade pays its own `cost` (both ways and borrowing), half when opened and half when closed."""
    C = pd.DataFrame(np.asarray(w["close"], float)).ffill().to_numpy()
    by_day = {d: g for d, g in z.groupby("enter")}
    cash, held, rows = 1.0, [], []
    for d in range(start, len(C)):
        stay = []
        for p in held:                                         # sales at the open come first and free their place
            if p["leave"] == d and p["early"]:
                cash += side * p["n"] * p["got"] - p["fee"]
            else:
                stay.append(p)
        value = cash + sum(p["n"] * C[d - 1, p["j"]] * side for p in stay)
        if d in by_day and len(stay) < slots:
            g = by_day[d]
            g = g.sort_values("rank", ascending=False, kind="stable") if "rank" in g else g
            have = {p["j"] for p in stay}
            for x in g[~g["j"].isin(have)].head(slots - len(stay)).itertuples(index=False):
                size = value / slots
                stay.append({"j": x.j, "n": size / x.paid, "leave": x.leave, "got": x.got, "early": x.how in AT_OPEN, "fee": x.cost / 2 * size})
                cash -= side * size + x.cost / 2 * size
        still = []
        for p in stay:
            if p["leave"] == d:
                cash += side * p["n"] * p["got"] - p["fee"]
            else:
                still.append(p)
        held = still
        now = cash + sum(side * p["n"] * C[d, p["j"]] for p in held)
        rows.append((d, now, len(held), sum(p["n"] * C[d, p["j"]] for p in held) / now if now > 0 else np.nan))
    return pd.DataFrame(rows, columns=["d", "value", "held", "invested"]).set_index("d")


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

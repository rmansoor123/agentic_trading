"""Four engines. Each turns a handful of facts known at the close into places among the day's tradable stocks (-0.5 to 0.5), and says which way they point (the plain average, nothing fitted), how much movement to expect, for how many
sessions it has said so, whether that is growing, and how many of its facts are known. The study and the evening run this same file."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from barstore.opportunity import features as F

FADE, STRONG = 63, 0.30                                 # sessions after which a report counts for nothing; the top fifth of the day (a place of 0.3 or more)


@dataclass(frozen=True)
class Engine:
    name: str
    idea: str                                           # the hypothesis, in words
    inputs: dict                                        # fact -> words
    horizon: int                                        # the holding time it was written for
    personas: tuple
    fails: str                                          # what would show that it is wrong in a trade


ENGINES = {
    "turn": Engine("Strength turning", "Investors move into a stock step by step, so a change in its strength goes on for a while",
                   {"t_market": "Strength against the market over 21 sessions, compared with the 63 before", "t_sector": "The same against its sector", "t_industry": "The same against its industry",
                    "t_line": "Its strength line is closer to a 63-day high than its price", "t_down": "What it does on days the market falls, 42 sessions"}, 21, ("swing", "momentum"),
                   "Strength against the market falls back below that of the 63 sessions before"),
    "squeeze": Engine("Compression and expansion", "Quiet trading stores disagreement, and the side that breaks out first has the news",
                      {"q_push": "Place in its 20-day range, times volume, weighted by how quiet it was three sessions before", "q_failed": "A breakout of the last 10 sessions that failed, counted the other way"}, 10, ("swing",),
                      "The price closes back inside the range it left"),
    "catalyst": Engine("Catalyst repricing", "Prices take weeks to take in a report",
                       {"k_surprise": "Surprise of the last report against the price", "k_move": "Move on the report beyond the market", "k_drift": "Move since the report beyond the market", "k_beats": "Beats minus misses among the last four",
                        "k_jump": "Last day of 10% or more on double volume"}, 10, ("swing", "momentum"), "The price gives back the move of the report day"),
    "leader": Engine("Sector and leadership", "Strength spreads inside an industry, and leaders stay leaders",
                     {"l_sector": "Sector over 63 days", "l_industry": "Industry over 21 days", "l_breadth": "Share of the industry above its 50-day average, change over 21 sessions", "l_highs": "New highs minus new lows in the industry, five sessions",
                      "l_place": "Place inside its industry over 63 days", "l_lead": "Sessions among its industry's leaders minus among its laggards, of 63"}, 42, ("momentum", "position"),
                     "The industry falls behind the market, or the stock drops out of its industry's upper half"),
}
NAMES = tuple(ENGINES)
OUT = ("dir", "move", "cover", "run", "gain")           # direction and movement as places, known share of the facts, sessions in a row strong (minus: against), change of the place over five sessions


def _events(D) -> dict[str, np.ndarray]:
    """Per session and stock: the surprise of the last report against the price of the evening before, beats minus misses of the last four, and the session of that report (NaN: none yet)."""
    from barstore.lab.testset import believable_reports
    e = D.read("earnings.parquet")
    e = e[e["ticker"].isin(D.pos) & e["actual"].notna() & e["estimate"].notna()]
    e = e[believable_reports(e)]
    day = e["report_date"].astype(str).str[:10]
    late = ~e["timing"].astype(str).str.contains("before", case=False)
    e = e.assign(d=np.where(late, np.searchsorted(D.I, day, side="right"), np.searchsorted(D.I, day, side="left")), j=e["ticker"].map(D.pos))
    e = e[(day >= D.start) & (e["d"] < D.T) & (e["d"] > 0)].sort_values(["j", "d", "period_end"]).drop_duplicates(["j", "d"], keep="last")
    way = np.sign(e["actual"] - e["estimate"])
    four = way.groupby(e["j"]).rolling(4, min_periods=1).sum().to_numpy()
    d, j = e["d"].to_numpy(int), e["j"].to_numpy(int)
    # the vendor divides old earnings by every later split; the price is divided the same way, so the ratio is the one of that evening
    price = D.raw.ffill(limit=3).to_numpy()[d - 1, j]
    a = D.read("corporate_actions.parquet")
    a = a[a["type"].eq("split") & a["ticker"].isin(D.pos)]
    splits = {t: (g["ex_date"].astype(str).to_numpy(), g["value"].to_numpy(float)) for t, g in a.sort_values("ex_date").groupby("ticker")}
    later = np.ones(len(e))
    for i, (t, x) in enumerate(zip(e["ticker"], D.I[d - 1])):
        if t in splits:
            later[i] = np.prod(splits[t][1][splits[t][0] > x])
    full = lambda v: pd.DataFrame(_put(D, d, j, v)).ffill(limit=FADE).to_numpy("float32")
    with np.errstate(all="ignore"):
        s = (e["actual"] - e["estimate"]).to_numpy(float) / (price / later)
    return {"surprise": full(np.clip(s, -.1, .1)), "beats": full(four), "at": full(d.astype(float))}


def _put(D, t, j, v) -> np.ndarray:
    a = np.full((D.T, D.N), np.nan, "float32")
    a[t, j] = v
    return a


def _since(a: np.ndarray, at: np.ndarray, before: int = 0) -> np.ndarray:
    """a today minus a at the close `before` sessions ahead of the session `at`."""
    k = np.where(np.isfinite(at), at, 0).astype(int) - before
    out = a - np.take_along_axis(a, np.maximum(k, 0), 0)
    return np.where(np.isfinite(at) & (k >= 0), out, np.nan)


def facts(D, b: dict) -> dict[str, np.ndarray]:
    """Every fact of every engine, sessions x stocks, NaN where unknown. D: system.detectors.Data. b: intel/lifecycle.py base()."""
    D.ok = F.eligible(D)
    traded = D.o.notna()
    known = D.ok.to_numpy(bool) & traded.to_numpy()
    c, own, sd = D.c, b["own"].where(D.c.notna()), b["sd"]
    u = lambda n: sd * n ** .5
    out: dict[str, np.ndarray] = {}
    put = lambda k, x: out.__setitem__(k, np.where(np.isfinite(v := (x.to_numpy("float32") if hasattr(x, "to_numpy") else np.asarray(x, "float32"))), v, np.nan))
    day = b["own"].diff().where(b["r"].notna())
    for k, line in (("t_market", own), ("t_sector", (day - F._group(D, day, D.ind_sector, 10)).fillna(0.0).cumsum().where(c.notna())), ("t_industry", (day - F._group(D, day, D.ind, 5)).fillna(0.0).cumsum().where(c.notna()))):
        put(k, (line - line.shift(21)) / u(21) - (line.shift(21) - line.shift(84)) / u(63))
    for k, names, least in (("t_sector", D.ind_sector, 10), ("t_industry", D.ind, 5)):                          # no group, no answer
        out[k][~np.isfinite(F._group(D, day, names, least).to_numpy())] = np.nan
    line = c.div(D.spy, axis=0)
    put("t_line", line / line.rolling(63, min_periods=42).max() - c / c.rolling(63, min_periods=42).max())
    down = day.where(np.repeat((b["m"] < 0).to_numpy()[:, None], D.N, 1))
    n = down.rolling(42, min_periods=8).count()
    put("t_down", down.rolling(42, min_periods=8).sum() / (sd * n ** .5))
    del down, n, line

    hi, lo = D.h.rolling(20, min_periods=15).max(), D.l.rolling(20, min_periods=15).min()
    width = D.sd20 / D.s20
    tight = (width / width.rolling(126, min_periods=F.MIN_DAYS).median()).shift(3).where(D.ok)
    quiet = 1 - tight.rank(axis=1, pct=True)
    vol = (D.v / D.v.shift(1).rolling(50, min_periods=30).mean()).clip(.3, 3)
    put("q_push", ((c - lo) / (hi - lo).where(hi > lo) - .5) * vol * quiet)
    top, low = c.shift(1).rolling(20, min_periods=15).max(), c.shift(1).rolling(20, min_periods=15).min()
    up, dn = c > top, c < low
    level_up, level_dn = top.where(up).ffill(limit=10), low.where(dn).ffill(limit=10)
    put("q_failed", ((c > level_dn).astype(float) - (c < level_up).astype(float)).where(c.notna() & top.notna()))
    q_move = quiet.to_numpy("float32"), vol.to_numpy("float32")
    del hi, lo, width, tight, top, low, up, dn, level_up, level_dn

    x, o, s0 = _events(D), own.ffill(limit=3).to_numpy(float), sd.to_numpy(float)
    age = np.arange(D.T)[:, None] - x["at"]
    fade = np.where((age >= 0) & (age < FADE), 1 - age / FADE, np.nan)
    on_day = _since(o, x["at"], 1) - _since(o, x["at"])
    with np.errstate(all="ignore"):
        put("k_surprise", x["surprise"] * fade)
        put("k_move", on_day / s0 * fade)
        put("k_drift", np.where(age > 0, _since(o, x["at"]) / (s0 * np.sqrt(np.maximum(age, 1))), 0.0) * fade)
        put("k_beats", x["beats"] * fade)
        big = np.where((D.rx.abs() >= .10) & (D.vr >= 2), np.sign(D.rx), np.nan)
        when = pd.DataFrame(np.where(np.isfinite(big), np.arange(D.T)[:, None], np.nan)).ffill(limit=FADE).to_numpy()
        gone = np.arange(D.T)[:, None] - when
        put("k_jump", np.where(np.isfinite(gone), pd.DataFrame(big).ffill(limit=FADE).to_numpy() * (1 - gone / FADE), 0.0))

    put("l_sector", F._group(D, D.ret(63), D.ind_sector, 10))
    put("l_industry", F._group(D, D.ret(21), D.ind, 5))
    wide = F._group(D, (c > D.s50).astype(float).where(c.notna()), D.ind, 5)
    put("l_breadth", wide - wide.shift(21))
    new = ((c >= c.rolling(63, min_periods=42).max()).astype(float) - (c <= c.rolling(63, min_periods=42).min()).astype(float)).where(c.notna())
    put("l_highs", F._group(D, new.rolling(5, min_periods=3).mean(), D.ind, 5))
    place = _inside(np.where(known, D.ret(63).to_numpy(), np.nan), D.ind)
    put("l_place", place - .5)
    lead = pd.DataFrame(np.where(np.isfinite(place), (place >= .8).astype(float) - (place <= .2), np.nan))
    put("l_lead", lead.rolling(63, min_periods=42).mean())
    spy21 = (D.spy / D.spy.shift(21) - 1).to_numpy()[:, None]
    out["moves"] = {"turn": np.abs(out["t_market"]), "squeeze": q_move, "catalyst": np.abs(out["k_move"]), "leader": np.abs(out["l_industry"] - spy21)}
    out["known"] = known
    return out


def _inside(x: np.ndarray, names: np.ndarray, least: int = 5) -> np.ndarray:
    """Place (0 to 1) of each stock inside its group on each day; NaN in a group of fewer than `least`."""
    out = np.full(x.shape, np.nan, "float32")
    for g in set(names) - {"", "Unknown"}:
        j = np.flatnonzero(names == g)
        if len(j) >= least:
            v = pd.DataFrame(x[:, j])
            n = v.notna().sum(axis=1)
            out[:, j] = ((v.rank(axis=1) - .5).div(n.where(n >= least), axis=0)).to_numpy("float32")
    return out


def places(x: np.ndarray, known: np.ndarray) -> np.ndarray:
    """Places of the day among the tradable stocks, -0.5 to 0.5; NaN stays NaN. Rounded first: the evening and the study read prices adjusted to different days, and their last digits differ."""
    with np.errstate(all="ignore"):
        v = pd.DataFrame(np.where(known, x.astype("float64"), np.nan))
        v = v.where(v.eq(0), np.sign(v) * 10.0 ** (np.round(np.log10(v.abs().where(v.ne(0))), 5)))
    return ((v.rank(axis=1) - .5).div(v.notna().sum(axis=1).replace(0, np.nan), axis=0) - .5).to_numpy("float32")


def run_length(strong: np.ndarray, against: np.ndarray) -> np.ndarray:
    """Sessions in a row in the top fifth (positive) or the bottom fifth (negative), today included."""
    out, now = np.zeros(strong.shape, "int16"), np.zeros(strong.shape[1], "int16")
    for i in range(len(strong)):
        now = np.where(strong[i], np.maximum(now, 0) + 1, np.where(against[i], np.minimum(now, 0) - 1, 0)).astype("int16")
        out[i] = now
    return out


def run(D, b: dict) -> tuple[dict[str, dict[str, np.ndarray]], dict[str, np.ndarray], np.ndarray]:
    """({engine: {dir, move, cover, run, gain}}, {fact: place}, known). Sessions x stocks."""
    f = facts(D, b)
    known, moves = f.pop("known"), f.pop("moves")
    out, seen = {}, {}
    for k, e in ENGINES.items():
        total, n = np.zeros(known.shape, "float32"), np.zeros(known.shape, "float32")
        for i in e.inputs:
            seen[i] = places(f[i], known)
            total += np.nan_to_num(seen[i])
            n += np.isfinite(seen[i])
        raw = np.where(known & (n > 0), total / len(e.inputs), np.nan)
        d = places(raw, known)
        m = moves[k]
        if isinstance(m, tuple):
            m = np.nanmean(np.stack([places(x, known) for x in m]), 0)
        before = np.vstack([np.full((5, d.shape[1]), np.nan, "float32"), d[:-5]])
        out[k] = {"dir": d, "move": places(m, known), "cover": np.where(known, n / len(e.inputs), np.nan).astype("float32"), "run": run_length(d >= STRONG, d <= -STRONG), "gain": d - before}
    return out, seen, known


def table(out: dict, t: np.ndarray, j: np.ndarray) -> pd.DataFrame:
    """One row for each session t and stock j: turn_dir, turn_move, ..."""
    return pd.DataFrame({f"{k}_{a}": out[k][a][t, j] for k in out for a in OUT})

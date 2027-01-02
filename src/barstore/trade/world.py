"""The prices and daily facts a trade can meet, sessions x stocks. Built from system.detectors.Data the same way for the studies and for every evening; the studies keep it on disk. A price is there only if the stock traded that day."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from barstore.alpha import board as B, engines as E
from barstore.intel import lifecycle as W
from barstore.opportunity import features as F, outcomes as O

PRICES = ("open", "high", "low", "close", "volume")
CATS = ("micro", "short", "medium")


class World:
    def __init__(self, days, names, a: dict[str, np.ndarray]):
        self.days, self.names, self.a = np.asarray(days), list(names), a
        self.T, self.N = a["close"].shape
        self.pos, self.day = {t: i for i, t in enumerate(self.names)}, {d: i for i, d in enumerate(self.days.tolist())}
        self._kept: dict = {}

    def __getitem__(self, k) -> np.ndarray:
        return self.a[k]

    @classmethod
    def build(cls, D, b: dict | None = None, got: dict | None = None, states: dict | None = None) -> "World":
        """D ends on the last session known. got: alpha/engines.py run()[0]; states: alpha/board.py wave_states()."""
        b = b or W.base(D.c, D.spy)
        got = got or E.run(D, b)[0]
        states = states or B.wave_states(D, b, {c: W.category(c, D.c, D.v, b) for c in CATS})
        real = D.o.notna() & D.c.notna()
        f = lambda x: x.where(real).to_numpy("float32")
        c = D.c.where(real)
        a = {"open": f(D.o), "high": f(D.h), "low": f(D.l), "close": f(D.c), "volume": f(D.v), "sd": b["sd"].to_numpy("float32")}
        a["last"] = c.ffill().to_numpy("float32")
        a["hi20"], a["lo20"] = D.h.where(real).rolling(20, min_periods=15).max().to_numpy("float32"), D.l.where(real).rolling(20, min_periods=15).min().to_numpy("float32")
        for n in (10, 20, 50):
            a[f"ma{n}"] = D.c.rolling(n, min_periods=int(n * .7)).mean().to_numpy("float32")
        d = {k: np.nan_to_num(got[k]["dir"]) for k in E.NAMES}
        up, dn = sum((v >= E.STRONG).astype("int8") for v in d.values()), sum((v <= -E.STRONG).astype("int8") for v in d.values())
        a["avg"] = np.mean(np.stack(list(d.values())), 0).astype("float32")
        a["lean"], a["catalyst"] = up - dn, got["catalyst"]["dir"].astype("float32")
        for cat in CATS:
            for s, u in ((1, "up"), (-1, "dn")):
                a[f"{cat}_{u}"] = states[cat][s].astype("int8")
        a["next_open"] = O.next_open(a["open"])
        on = real.to_numpy()
        a["ends"] = np.where(on.any(0), D.T - 1 - on[::-1].argmax(0), -1).astype("int32")          # the last session each stock traded
        a["lost"] = np.asarray(D.lost, bool)
        a["doubted"] = np.zeros((D.T + 1, D.N), "int32") if D.doubted is None else np.asarray(D.doubted, "int32")
        ok = F.eligible(D).shift(1).fillna(False).to_numpy(bool)
        prev = D.c.shift(1).to_numpy()
        with np.errstate(all="ignore"):
            n = np.maximum((ok & on).sum(1), 1)
            move = lambda x: np.where(ok & on & (np.abs(x / prev - 1) < 1.5), x / prev - 1, 0.0).sum(1) / n
            day, first = move(D.c.to_numpy()), move(D.o.to_numpy())
        a["avg_c"] = np.cumprod(1 + day)
        a["avg_o"] = np.r_[1.0, a["avg_c"][:-1]] * (1 + first)
        a["spy_o"], a["spy_c"] = (np.asarray(D.spy_bars[k], float).ravel() for k in ("open", "close"))
        return cls(D.I, D.cols, a)

    def save(self, folder) -> None:
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        for k, v in self.a.items():
            np.save(folder / f"{k}.npy", v)
        pd.Series(self.days).to_csv(folder / "days.csv", index=False, header=False)
        pd.Series(self.names).to_csv(folder / "names.csv", index=False, header=False)

    @classmethod
    def load(cls, folder) -> "World":
        folder = Path(folder)
        read = lambda n: pd.read_csv(folder / n, header=None, dtype=str, keep_default_na=False)[0].tolist()
        return cls(read("days.csv"), read("names.csv"), {f.stem: np.load(f, mmap_mode="r") for f in folder.glob("*.npy")})

    def signal(self, name: str, side: int, h: int) -> np.ndarray:
        """True at a close after which the exit rule `name` wants a trade on this side to end at the next open."""
        from barstore.trade import rules as R
        key = (name, side, {"fade": R.FAST, "lag": R.SLOW, "trend": R.MEAN, "tired": B.WAVE}.get(name, {}).get(h))
        if key in self._kept:
            return self._kept[key]
        c, sd = self.a["last"], self.a["sd"]
        with np.errstate(all="ignore"):
            if name in ("fade", "lag"):
                n = key[2]
                was = np.full(c.shape, np.nan, "float32")
                was[n:] = c[n:] / c[:-n] - 1
                if name == "lag":
                    m = np.asarray(self.a["spy_c"])
                    was[n:] -= (m[n:] / m[:-n] - 1)[:, None].astype("float32")
                out = side * was < -.5 * sd * n ** .5
            elif name == "trend":
                out = side * (c - self.a[f"ma{key[2]}"]) < 0
            elif name == "tired":
                out = np.isin(self.a[f"{key[2]}_{'up' if side > 0 else 'dn'}"], (B.STATES.index("exhaustion"), B.STATES.index("failure or reversal")))
            elif name == "stale":
                out = ~(side * self.a["catalyst"] > 0)
            elif name == "thesis":
                out = side * self.a["lean"] < 0
            else:
                raise KeyError(name)
        self._kept[key] = out
        return out


def plain(w: dict[str, np.ndarray], sd: np.ndarray, lost: np.ndarray | None = None, doubted: np.ndarray | None = None) -> World:
    """A world from prices alone (sessions x stocks, NaN where not traded), for plans that read no engine. sd: usual daily swing."""
    a = {k: np.asarray(w[k], "float32") for k in ("open", "high", "low", "close")}
    T, N = a["close"].shape
    a["volume"] = np.asarray(w.get("volume", np.ones((T, N))), "float32")
    on = np.isfinite(a["open"]) & np.isfinite(a["close"])
    for k in ("open", "high", "low", "close", "volume"):
        a[k] = np.where(on, a[k], np.nan).astype("float32")
    c = pd.DataFrame(a["close"])
    a |= {"sd": np.asarray(sd, "float32"), "last": c.ffill().to_numpy("float32"), "hi20": pd.DataFrame(a["high"]).rolling(20, min_periods=1).max().to_numpy("float32"), "lo20": pd.DataFrame(a["low"]).rolling(20, min_periods=1).min().to_numpy("float32")}
    for n in (10, 20, 50):
        a[f"ma{n}"] = c.rolling(n, min_periods=1).mean().to_numpy("float32")
    a["lean"], a["catalyst"], a["avg"] = np.zeros((T, N), "int8"), np.zeros((T, N), "float32"), np.zeros((T, N), "float32")
    for cat in CATS:
        a[f"{cat}_up"] = a[f"{cat}_dn"] = np.zeros((T, N), "int8")
    a["next_open"], a["ends"] = O.next_open(a["open"]), np.where(on.any(0), T - 1 - on[::-1].argmax(0), -1).astype("int32")
    a["lost"], a["doubted"] = np.zeros(N, bool) if lost is None else np.asarray(lost, bool), np.zeros((T + 1, N), "int32") if doubted is None else np.asarray(doubted, "int32")
    for k in ("avg_o", "avg_c", "spy_o", "spy_c"):
        a[k] = np.asarray(w.get(k, np.ones(T)), float)
    return World(np.arange(T).astype(str), [str(i) for i in range(N)], a)

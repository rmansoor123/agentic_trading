"""The regimes of one evening, by the code that told the past. D: system.detectors.Data, ending on the evening."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.opportunity import features as F
from barstore.regime import groups as G, market as M, stock as S

BACK = 90                                               # sessions needed for turns: 42 back, 21 without the sign, and the week before
WIDE = ("r_21", "r_63", "r_126", "tight", "v_updown", "d_200")


def breadth(D) -> tuple[pd.Series, pd.Series]:
    """Shares of the tradable stocks above their averages of 50 and 200 sessions, as in opportunity/features.py."""
    known = D.c.notna() & D.ok
    n = known.sum(axis=1)
    f = lambda a: (D.c > a).astype(float).where(known).sum(axis=1) / n.where(n >= 50)
    return f(D.s50), f(D.s200)


def read(D, z: pd.DataFrame, sd) -> dict:
    """z: tonight's stocks (index ticker) with stock.NEED, e_beat, e_move, m_spy_21, m_spy_63 and the wave stages; sd: usual daily swing of each.
    {market, series, industries, sectors, stocks (one row each: stock.describe, group (code), group_name, quiet_before, market, firm, and turn_NAME), turning}."""
    D.ok = F.eligible(D)
    b50, b200 = breadth(D)
    m = M.table(D.spy.reset_index(drop=True), b50.reset_index(drop=True), b200.reset_index(drop=True))
    idx = np.arange(D.T)
    plain = lambda x: pd.DataFrame(x.to_numpy(), idx)
    clean = lambda a: np.array([x if isinstance(x, str) else "" for x in a], object)
    real = D.o.notna() & D.c.notna()
    close, ok = plain(D.c.where(real)), plain(D.ok & real).astype(bool)
    ind, sec = clean(D.ind), clean(D.ind_sector)
    spy = pd.Series(D.spy.to_numpy(float))
    a = {"industry": G.states(close, ok, ind, spy), "sector": G.states(close, ok, sec, spy)}
    state = G.of_stocks(a["industry"], a["sector"], ind, sec)
    lead, j = np.isin(state, G.LEADING), np.array([D.pos[t] for t in z.index])
    x, t, k = F.table(D, first=str(D.I[max(D.T - BACK, 0)]), only=WIDE)
    w = {}
    for n, c in (("half", "r_126"), ("month", "r_21"), ("quarter", "r_63"), ("width", "tight"), ("buying", "v_updown"), ("d_200", "d_200")):
        v = np.full((D.T, D.N), np.nan, "float32")
        v[t, k] = x[c] if n == "d_200" else S.place(x[c], t)
        w[n] = v
    last = D.c.where(real).ffill().to_numpy("float32")
    hi = D.h.where(real).rolling(20, min_periods=15).max().to_numpy("float32")
    wide_sd = np.full((D.T, D.N), np.nan)
    wide_sd[-1, j] = np.asarray(sd, float)
    turns = {n: on for n, (on, _) in S.turns(w, last, hi, wide_sd).items()}
    turns["group"] = G.turned(state) & ok.to_numpy()
    s = S.describe(z, sd)
    s["group"], s["group_name"] = state[-1, j], [G.STATES[c] for c in state[-1, j]]
    s["group_lead"], s["market"], s["firm"] = lead[-1, j], int(m["state"].iloc[-1]), int(m["confirmed"].iloc[-1])
    s["quiet_before"] = 1 - w["width"][-2, j]
    s["d_50"], s["e_beat"], s["e_move"] = z["d_50"].to_numpy(float), z["e_beat"].to_numpy(float), z["e_move"].to_numpy(float)
    for n, on in turns.items():
        since = np.full(len(j), np.nan)
        for b in range(S.WITHIN):                                                           # sessions since it began to turn
            hit = on[D.T - 1 - b, j] & np.isnan(since)
            since[hit] = b
        s[f"turn_{n}"] = since
    say = lambda g: [{"name": c, "state": G.STATES[int(g["state"][c].iloc[-1])], "ahead_21": _f(g["ahead_21"][c].iloc[-1]), "ahead_63": _f(g["ahead_63"][c].iloc[-1]), "above": _f(g["above"][c].iloc[-1]), "was": _f(g["was"][c].iloc[-1]), "stocks": int(g["n"][c].iloc[-1]), "apart": bool(g["apart"][c].iloc[-1]),
                      "since": int((g["state"][c].to_numpy()[::-1] != g["state"][c].iloc[-1]).argmax()) if (g["state"][c] != g["state"][c].iloc[-1]).any() else D.T} for c in g["state"].columns if np.isfinite(g["ahead_63"][c].iloc[-1])]
    return {"market": M.say(m.iloc[-1]), "series": m, "industries": say(a["industry"]), "sectors": say(a["sector"]), "stocks": s}


def _f(x) -> float | None:
    return None if not np.isfinite(x) else round(float(x), 4)

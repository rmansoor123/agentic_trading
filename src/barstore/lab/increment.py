"""Does a candidate short add to the shorts already live? Pre-registered 2026-12-24
(docs/superpowers/specs/2026-12-24-short-increment-test-design.md)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.factoreval import factor_correlation
from barstore.lab.legs import signal_ranks
from barstore.lab.registry import Signal

MIN_NAMES = 20


def max_correlation(panel: pd.DataFrame, candidate: Signal, live: list[Signal],
                    sample_every: int = 5) -> dict[str, float]:
    """Mean oriented rank correlation of the candidate with each live signal."""
    dates = sorted(panel["date"].unique())[::sample_every]
    s = panel[panel["date"].isin(set(dates))]
    out = {}
    for sig in live:
        two = pd.DataFrame({"date": s["date"],
                            "a": candidate.orientation * s[candidate.column].astype("float64"),
                            "b": sig.orientation * s[sig.column].astype("float64")})
        c = factor_correlation(two, ["a", "b"], min_names=50)
        out[sig.name] = float("nan") if c.empty else float(c.loc["a", "b"])
    return out


def mean_rank(panel: pd.DataFrame, columns: list[str]) -> pd.Series:
    """Mean percentile rank of the columns; blank unless every column has a value."""
    r = pd.DataFrame({c: signal_ranks(panel, c, 1) for c in columns})
    return r.mean(axis=1).where(r.notna().all(axis=1))


def controlled_short(panel: pd.DataFrame, candidate: Signal, control: pd.Series, horizon: int,
                     groups: int = 5, quantile: float = 0.2) -> pd.Series:
    """Short-side excess of the candidate's lowest fifth against the average stock in the same
    control group, averaged equally over the groups. Ranks come from what was known on the date;
    a missing forward return never changes them. A date needs every group."""
    d = pd.DataFrame({"date": panel["date"], "fwd": panel[f"w_fwd_{horizon}"].astype("float64"),
                      "x": candidate.orientation * panel[candidate.column].astype("float64"),
                      "c": control})
    d = d.dropna(subset=["x", "c"])
    pct = d.groupby("date")["c"].rank(pct=True, method="average")
    d["g"] = np.ceil(pct * groups).clip(1, groups).astype(int)
    key = [d["date"], d["g"]]
    n = d.groupby(key)["x"].transform("size")
    low = (d.groupby(key)["x"].rank(pct=True) <= quantile) & (n >= MIN_NAMES)
    d = d.assign(low=low).dropna(subset=["fwd"])
    bench = d.groupby(["date", "g"])["fwd"].mean()
    leg = d[d["low"]].groupby(["date", "g"])["fwd"].mean()
    wide = (bench - leg).unstack("g").reindex(columns=range(1, groups + 1))
    return wide.mean(axis=1, skipna=False).dropna().sort_index()


def side_score(panel: pd.DataFrame, signals: list[Signal], side: str) -> pd.Series:
    """lab_leads.score_side for every date at once."""
    strength = {}
    for s in signals:
        p = signal_ranks(panel, s.column, s.orientation, MIN_NAMES)
        n = p.notna().groupby(panel["date"]).transform("sum")
        strength[s.name] = p if side == "long" else 1.0 - p + 1.0 / n.where(n > 0)
    st = pd.DataFrame(strength)
    fams: dict[str, list[str]] = {}
    for s in signals:
        fams.setdefault(s.family, []).append(s.name)
    score = pd.DataFrame({f: st[names].mean(axis=1) for f, names in fams.items()}).mean(axis=1)
    return score.where(st.isna().sum(axis=1) <= len(signals) / 2)


def short_score(panel: pd.DataFrame, signals: list[Signal]) -> pd.Series:
    return side_score(panel, signals, "short")


def list_return(panel: pd.DataFrame, score: pd.Series, horizon: int, quantile: float = 0.2) -> pd.Series:
    """Mean forward return per date of the fifth with the highest short score."""
    top = score.groupby(panel["date"]).rank(pct=True) > 1 - quantile
    return panel.loc[top, f"w_fwd_{horizon}"].astype("float64").groupby(panel.loc[top, "date"]).mean()


def top_n(panel: pd.DataFrame, score: pd.Series, sector: pd.Series,
          n: int = 20, per_sector: int = 3) -> pd.Index:
    """Rows on each date's list: the top `n` scores with at most `per_sector` a sector."""
    d = pd.DataFrame({"date": panel["date"], "s": score, "sec": sector.fillna("(none)")}).dropna(subset=["s"])
    d = d.sort_values(["date", "s"], ascending=[True, False], kind="stable")
    d = d[d.groupby(["date", "sec"]).cumcount() < per_sector]
    return d.index[d.groupby("date").cumcount() < n]


def top_n_return(panel: pd.DataFrame, score: pd.Series, sector: pd.Series, horizon: int,
                 n: int = 20, per_sector: int = 3) -> pd.Series:
    """Mean forward return per date of the top-n list."""
    d = panel.loc[top_n(panel, score, sector, n, per_sector)]
    return d[f"w_fwd_{horizon}"].astype("float64").groupby(d["date"]).mean()

"""The lab: any mix of setups, filters, ways to score, holding times and exits, tried on past trades that were made by the shared engine. The years 2014 to 2020 are always shown. 2021 to 2026 stay
closed until they are asked for, because a mix that was picked by looking at them proves nothing. Every run is written down, and the chance of luck is corrected for the number of runs."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import numpy as np
import pandas as pd

from barstore.intel import market as K, setups as S, study as Y
from barstore.opportunity import store

LATELY = 5                                             # a strategy counts as agreeing when it named the stock within five sessions
COLUMNS = ["kind", "side", "exit", "ticker", "d", "net", "ex", *S.SCORES, "market", "agree", "differ"]
DEFAULT = {"category": "medium", "kinds": ["resume"], "side": "both", "exit": "stop", "weights": {k: 1 for k in S.SCORES}, "least": 0, "most_risk": 100, "markets": [], "agree": 0, "clean": False, "top": 0}
LIMITS = {"top": (0, 50), "least": (0, 95), "most_risk": (5, 100), "agree": (0, 5)}


def build(out: Path, root: str, strategies: pd.DataFrame, to: Path) -> None:
    """The trades of the study with the state of the market that evening and how many strategies named the stock on the same and on the other side."""
    m = pd.concat([store.read(root, features=["m_spy_200", "m_spy_63", "m_above200", "m_vol"], first=y, last=y).drop_duplicates("date") for y in store.years(root)]).set_index("date").sort_index()
    state = pd.Series(K.regime(m), m.index)
    at = {d: i for i, d in enumerate(m.index)}
    s = strategies.assign(t=strategies["d"].map(at)).dropna(subset=["t"])
    s = pd.concat([s.assign(t=s["t"].astype(int) + k) for k in range(LATELY)]).drop_duplicates(["n", "side", "ticker", "t"]).groupby(["side", "ticker", "t"]).size()
    to.mkdir(parents=True, exist_ok=True)
    for name in S.HOLD:
        z = pd.read_parquet(out / f"trades_{name}.parquet")
        t = z["d"].map(at)
        own, other = np.where(z["side"] > 0, "buy", "short"), np.where(z["side"] > 0, "short", "buy")
        count = lambda side: s.reindex(pd.MultiIndex.from_arrays([side, z["ticker"], t])).fillna(0).to_numpy("int8")
        z = z.assign(market=z["d"].map(state), agree=count(own), differ=count(other)).astype({k: "float32" for k in ("net", "ex", *S.SCORES)} | {"side": "int8"})
        z = z[COLUMNS].sort_values(["exit", "kind", "side", "d"], kind="stable")
        z.to_parquet(to / f"{name}.tmp", index=False, row_group_size=50_000)
        (to / f"{name}.tmp").replace(to / f"{name}.parquet")


def clean(spec: dict) -> dict:
    """The request with only known choices; anything else is an error in words."""
    s = {**DEFAULT, **{k: v for k, v in spec.items() if k in DEFAULT and v is not None}}
    if s["category"] not in S.HOLD or s["exit"] not in S.EXITS or s["side"] not in ("buy", "short", "both"):
        raise ValueError("Unknown holding time, exit or side")
    s["kinds"], s["markets"] = sorted(set(s["kinds"])), sorted(set(s["markets"]))
    if not s["kinds"] or set(s["kinds"]) - set(S.TYPES) or set(s["markets"]) - set(K.STATES):
        raise ValueError("Choose at least one setup, and only known ones")
    s["weights"] = {k: float(np.clip(float(s["weights"].get(k, 0)), 0, 5)) for k in S.SCORES}
    if not any(s["weights"].values()):
        raise ValueError("At least one score needs a weight")
    for k, (a, b) in LIMITS.items():
        s[k] = int(np.clip(int(s[k]), a, b))
    s["clean"] = bool(s["clean"])
    return s


def pick(folder: Path, s: dict) -> pd.DataFrame:
    f = [("exit", "==", s["exit"]), ("kind", "in", s["kinds"])] + ([("side", "==", 1 if s["side"] == "buy" else -1)] if s["side"] != "both" else [])
    z = pd.read_parquet(folder / f"{s['category']}.parquet", filters=f)
    total = sum(s["weights"].values())
    z["score"] = sum(w * (100 - z[k] if k == "risk" else z[k]) for k, w in s["weights"].items() if w) / total
    m = (z["score"] >= s["least"]) & (z["risk"] <= s["most_risk"]) & (z["agree"] >= s["agree"])
    if s["clean"]:
        m &= z["differ"] == 0
    if s["markets"]:
        m &= z["market"].isin(s["markets"])
    z = z[m]
    if s["top"]:
        z = z[z.groupby(["d", "side"])["score"].rank(ascending=False, method="first") <= s["top"]]
    return z.reset_index(drop=True)


def measure(z: pd.DataFrame, hold: int, runs: int) -> dict:
    """Expectancy, spread, deepest fall and whether the score sorts them. A month counts once in the running total, whatever its number of trades."""
    if len(z) < 50:
        return {"trades": len(z)}
    ex, month = Y.sure(z["ex"], z["d"], hold), z["d"].str[:7]
    won, total = z["net"] > 0, z.groupby(month)["net"].mean().cumsum()
    top = z.groupby(month)["score"].rank(pct=True) > .8
    rest = month.map(z["ex"].where(~top).groupby(month).mean())
    f = lambda v: None if not np.isfinite(v) else round(float(v), 5)
    return {"trades": len(z), "net": f(z["net"].mean()), "win": f(won.mean()), "gain": f(z["net"][won].mean()), "loss": f(z["net"][~won].mean()), "ex": ex, "luck": None if ex is None else round(min(1.0, ex["p"] * max(runs, 1)), 4),
            "fall": f((total - total.cummax().clip(lower=0)).min()), "sorting": Y.sure((z["ex"] - rest)[top], z["d"][top], hold), "years": [{"y": y, "ex": f(g["ex"].mean()), "net": f(g["net"].mean()), "n": len(g)} for y, g in z.groupby(z["d"].str[:4])]}


def runs(log: Path) -> list[dict]:
    return [json.loads(x) for x in log.read_text().splitlines() if x.strip()] if log.exists() else []


def latest(log: Path) -> list[dict]:
    """Every mix once, newest first, as it stands now."""
    return list({json.dumps(r["spec"], sort_keys=True): r for r in reversed(sorted(runs(log), key=lambda r: (r["checked"], r["at"]), reverse=True))}.values())[::-1]


def run(folder: Path, spec: dict, check: bool = False) -> dict:
    """One experiment. It is counted once, however often the same mix is run; opening the later years is written down as well."""
    s, log = clean(spec), folder / "runs.jsonl"
    old, key = runs(log), json.dumps(s, sort_keys=True)
    before = next((r for r in old if json.dumps(r["spec"], sort_keys=True) == key), None)
    n = len({json.dumps(r["spec"], sort_keys=True) for r in old} | {key})
    z, hold = pick(folder, s), S.HOLD[s["category"]]
    out = {"spec": s, "runs": n, "hold": hold, "learn": measure(z[z["d"] < Y.SPLIT].reset_index(drop=True), hold, n)}
    if check:
        out["check"] = measure(z[z["d"] >= Y.SPLIT].reset_index(drop=True), hold, n)
    if before is None or (check and not any(r["checked"] for r in old if json.dumps(r["spec"], sort_keys=True) == key)):
        brief = lambda m: None if m is None else {k: m.get(k) for k in ("trades", "net")} | {"ex": (m.get("ex") or {}).get("mean")}
        with open(log, "a") as f:
            f.write(json.dumps({"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "spec": s, "checked": check, "learn": brief(out["learn"]), "check": brief(out.get("check"))}) + "\n")
    return out

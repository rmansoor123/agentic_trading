"""data/testset/: the live store plus dead companies, for tests only. Everything but the four rebuilt tables is a link to the live file, so it is never copied and never changed.
  .venv/bin/python scripts/build_testset.py [folder] [share of the last price left after a failure]"""
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from barstore.lab import testset as T  # noqa: E402

AFTER = float(sys.argv[2]) if len(sys.argv) > 2 else T.AFTER      # share of the last price that holders of a failed company got: 0.7 is an estimate, so tests are repeated with 1 and 0.3
t0, live, out = time.time(), Path("data").resolve(), Path(sys.argv[1] if len(sys.argv) > 1 else "data/testset").resolve()
out.mkdir(exist_ok=True)
for f in ("benchmark.parquet", "sentiment.parquet", "insider.parquet", "macro", "themes_bitcoin.parquet"):
    if not (out / f).exists() and (live / f).exists():
        (out / f).symlink_to(live / f)
if (out / "flow").is_symlink():
    (out / "flow").unlink()                                                    # only the link; the live folder stays
(out / "flow").mkdir(exist_ok=True)
for f in (live / "flow").iterdir():
    if f.name != "short_interest.parquet" and not (out / "flow" / f.name).exists():
        (out / "flow" / f.name).symlink_to(f)
names = pd.read_parquet(live / "delisted/list.parquet")
d = pd.concat([pd.read_parquet(f) for f in sorted((live / "delisted/parts").glob("*.parquet"))])
d = d.rename(columns={"asked": "ticker"}).assign(ticker=lambda x: x["ticker"] + T.DEAD)
big = (d["close"] * d["volume"]).gt(2e7).groupby(d["ticker"]).sum()                     # the tests only ever look at stocks trading $20M or more a day
d = d[d["ticker"].isin(big.index[big >= 10]) & ~d["ticker"].str.contains(r"-(?:WS|WT|UN|U|W|R|RI)[A-Z]?~$")]          # no warrants, units or rights
b = pd.read_parquet(live / "bars.parquet", columns=["ticker", "date", "open", "high", "low", "close", "volume"])
b["date"] = b["date"].astype(str).str[:10]
common = pd.read_parquet(live / "securities.parquet")
alive = b[b["ticker"].isin(common.loc[common["type"].eq("common"), "ticker"]) & (b["date"] >= "2000") & (b["close"] >= 5)][["ticker", "date", "close"]]
d, twins = T.clean_dead(d, names, alive)
mixed, start = T.two_companies(d.reset_index(drop=True))
d = d[~d["ticker"].isin(mixed) & (d["date"] >= d["ticker"].map(start).fillna(""))]
d, crashes = T.false_crashes(d.sort_values(["ticker", "date"], kind="stable"))                # after the mixed records are gone
print(len(mixed), "dead symbols left out because their record mixes companies,", len(start), "start later:", mixed[:12], list(start.items())[:12])
a = T.dead_actions(d)
d = T.last_payment(d, sorted(b.loc[b["ticker"].eq("SPY"), "date"]), AFTER)
pd.concat([b, d[b.columns]]).to_parquet(out / "bars.parquet", index=False)
acts = pd.read_parquet(live / "corporate_actions.parquet").assign(ex_date=lambda x: x["ex_date"].astype(str).str[:10]).reset_index(drop=True)
acts, splits = T.repair_splits(acts, b[b["ticker"].isin(set(acts.loc[acts["type"].eq("split"), "ticker"]))].sort_values(["ticker", "date"], kind="stable").reset_index(drop=True), set(common.loc[~common["type"].eq("common"), "ticker"]))
splits.to_csv(out / "repaired_splits.csv", index=False)
crashes.to_csv(out / "false_crashes.csv", index=False)
print("splits that did not fit:", splits["did"].value_counts().to_dict(), "| false crashes:", crashes["did"].value_counts().to_dict())
pd.concat([acts, a]).to_parquet(out / "corporate_actions.parquet", index=False)
s = d.groupby("ticker")["date"].agg(["min", "max"]).reset_index().set_axis(["ticker", "first_date", "last_date"], axis=1)
s = s.assign(type="common", is_active=False, name=s["ticker"].str[:-1].map(names.drop_duplicates("code").set_index("code")["name"]), industry=None, sector=None)
prof = live / "delisted/profile.parquet"
if prof.exists():
    p = pd.read_parquet(prof).set_index("ticker")
    s["industry"], s["sector"] = s["ticker"].map(p["industry"]), s["ticker"].map(p["sector"])
si = T.lend(pd.read_parquet(live / "flow/short_interest.parquet"), s, common)
si.to_parquet(out / "flow/short_interest.parquet", index=False)
print("dead companies with short interest:", si.loc[si["ticker"].str.endswith(T.DEAD), "ticker"].nunique())
sec = common.assign(first_date=common["first_date"].astype(str), last_date=common["last_date"].astype(str))
pd.concat([sec, s]).to_parquet(out / "securities.parquet", index=False)
for name, extra in (("earnings.parquet", "earnings.parquet"), ("fundamentals/quarters.parquet", "quarters.parquet")):
    x = pd.read_parquet(live / name)
    if (live / "delisted" / extra).exists():
        x = pd.concat([x, pd.read_parquet(live / "delisted" / extra)])
    for k in ("report_date", "period_end", "quarter", "filed"):
        if k in x:
            x[k] = x[k].astype(object).where(x[k].notna(), None).map(lambda v: None if v is None else str(v)[:10])
    (out / name).parent.mkdir(exist_ok=True)
    x.to_parquet(out / name, index=False)
yr = d[(d["close"] * d["volume"] > 2e7) & (d["close"] > 5)]
print(len(names), "listed;", d["ticker"].nunique(), "dead companies used;", len(twins), "renamed ones left out;", len(a), "adjustments")
print("dead companies trading $20M+, by year:", yr.groupby(yr["date"].str[:4])["ticker"].nunique().loc["2000":].to_dict())
print("last year of trading:", s.groupby(s["last_date"].str[:4]).size().loc["2000":].to_dict(), round(time.time() - t0), "s")

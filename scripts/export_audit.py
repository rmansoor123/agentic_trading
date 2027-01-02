# scripts/export_audit.py
"""Writes everything the platform shows into a dated folder for an outside reviewer. Read only: it asks the app for the same answers the pages get and changes nothing.

    .venv/bin/python scripts/export_audit.py
    .venv/bin/python scripts/export_audit.py --target /some/folder --url http://localhost:8001 --shots

  --target  where to write; by default the folder audit_exports beside the project. Never inside the project, because its repository is public.
  --url     the running app. Without an answer there, the app is started inside this command for the time of the export.
  --shots   also saves a picture of every page (needs Chrome). Optional; nothing depends on it.

The folder is audit_exports/DATE/TIME-PHASE/. A snapshot is never changed or overwritten, and nothing is sent anywhere. The command can be run by a timer before the open, during the session and after the close: the phase is in the name."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / "src", ROOT / "webapp/backend"):
    sys.path.insert(0, str(p))

from barstore.audit import clean as CL, pages as PG, write as WR                                       # noqa: E402
from barstore.market_calendar import ET                                                                # noqa: E402

PHASE = {"before the open": "pre-market", "open": "intraday", "after the close": "post-market", "closed": "market-closed"}
WAIT, AT_ONCE = 75, 4


class Refused(RuntimeError):
    """The app answered that it does not do this, and why."""


def told(code: int, body: bytes) -> Exception:
    try:
        d = json.loads(body).get("detail")
    except (ValueError, AttributeError):
        d = None
    return Refused(CL.clean(d)[:300]) if code == 422 and isinstance(d, str) else RuntimeError(f"HTTP {code}")


def over_http(url: str):
    def get(address: str):
        try:
            with urllib.request.urlopen(urllib.request.Request(url.rstrip("/") + address, method="GET"), timeout=WAIT) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            raise told(e.code, e.read()) from None
    return get


def inside(data_dir: str):
    """The app without a server: no job or stream of it is started."""
    from app import create_app
    from fastapi.testclient import TestClient
    c = TestClient(create_app(data_dir))

    def get(address: str):
        r = c.get(address)
        if r.status_code >= 400:
            raise told(r.status_code, r.content)
        return r.json()
    return get


def fetch(get, addresses: list[str]) -> dict[str, dict]:
    """{address: {data or error, seconds}}. An address that fails is kept with what went wrong."""
    def one(a: str):
        t = time.time()
        try:
            return a, {"data": get(a), "seconds": round(time.time() - t, 2)}
        except Refused as e:
            return a, {"error": str(e), "refused": True, "seconds": round(time.time() - t, 2)}
        except Exception as e:                                                                         # noqa: BLE001: whatever it is goes into the inventory
            return a, {"error": f"{type(e).__name__}: {CL.clean(str(e))[:200]}" if not str(e).startswith("HTTP") else str(e), "seconds": round(time.time() - t, 2)}
    with ThreadPoolExecutor(AT_ONCE) as pool:
        return dict(pool.map(one, addresses))


def fill(address: str, tickers: list[str], day: str, scored: str) -> list[str]:
    a = address.replace("{day}", day).replace("{scored}", scored)
    return [a.replace("{ticker}", urllib.parse.quote(t)) for t in tickers] if "{ticker}" in a else [a]


def commit() -> str | None:
    try:
        return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def settings_values() -> tuple[str, ...]:
    """The values of the settings file, only to make sure that none of them is in the export. They are never printed."""
    p = ROOT / ".env"
    return tuple(v.strip().strip("\"'") for line in (p.read_text().splitlines() if p.exists() else []) if "=" in line and not line.lstrip().startswith("#") for k, v in [line.split("=", 1)] if CL.SECRET.search(k))


def whole_records(data_dir: str) -> tuple[list[dict], dict]:
    """Every opportunity of the last evening with its present state and everything that happened to it; and the page file itself."""
    from barstore.registry import store
    p = Path(data_dir, "opportunity/registry.json")
    page = json.loads(p.read_text())
    life = store.now(store.load(data_dir)[1])
    return [r | {"lifecycle": r["lifecycle"] | {"state_now": life.get(r["identity"]["id"], {}).get("state"), "history": life.get(r["identity"]["id"], {}).get("history", [])}} for r in page["records"]], page


def main(data_dir: str, target: Path, url: str | None = None, now: dt.datetime | None = None, get=None, shots: bool = False) -> Path:
    from barstore.registry import fresh
    t0, now, target = time.time(), (now or dt.datetime.now(ET)).astimezone(ET), Path(target).resolve()
    if target == ROOT or ROOT in target.parents:
        raise SystemExit("The export must not be written into the project: its repository is public. Choose another folder with --target.")
    how = "given"
    if get is None:
        try:
            get, how = over_http(url), f"the running app at {url}"
            get("/api/health")
        except Exception:                                                                              # noqa: BLE001: no app there
            get, how = inside(data_dir), "the app inside this command; the live stream is then empty"
    clock = fresh.clock(now)
    name = f"{now:%H%M%S}-{PHASE[clock['phase']]}"
    tmp = WR.place(target, clock["today"], name)
    try:
        return export(data_dir, tmp, target / clock["today"] / name, get, how, url, now, clock, shots, t0)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)                                                         # only the unfinished folder of this very run
        raise


def export(data_dir, tmp: Path, final: Path, get, how: str, url, now, clock: dict, shots: bool, t0: float) -> Path:
    first = fetch(get, ["/api/plan", "/api/meta", "/api/freshness"])
    plan = first["/api/plan"].get("data") or {}
    tickers = [c["ticker"] for k in ("buys", "shorts") for c in (plan.get(k) or [])[:1]] or ["SPY"]                      # one of each side: a single stock takes the app many seconds
    day = clock["last_session"]
    scored = (dt.date.fromisoformat(day) - dt.timedelta(days=30))
    scored = fresh_day(scored).isoformat()
    want = {(p, a): fill(a, tickers, day, scored) for p in PG.PAGES for a, _ in p.reads}
    got = first | fetch(get, sorted({a for v in want.values() for a in v} - set(first)))
    for a, r in got.items():
        if "data" in r:
            r["data"] = CL.clean(CL.special(a, r["data"]))
    inventory, complete = [], []
    for p in PG.PAGES:
        answers = {a: (got[a] | ({"data": WR.part(got[a]["data"], keys)} if "data" in got[a] else {})) for (q, raw), v in want.items() if q is p for keys in [dict(p.reads)[raw]] for a in v}
        state, why = WR.state(answers)
        f = WR.slug(p.page, p.tab) + ".json"
        seen = {k: v for r in answers.values() if "data" in r for k, v in WR.stamps(r["data"]).items()}
        entry = {"module": WR.slug(p.page), "page": p.page, "tab": p.tab, "route": "/" + p.route, "state": state, "why": why, "note": p.note, "file": f"module_outputs/{f}", "times_and_versions": seen, "reads": [{"address": a, "seconds": r["seconds"], **({"error": r["error"]} if "error" in r else {})} for a, r in answers.items()]}
        inventory.append(entry)
        WR.dump(tmp / "module_outputs" / f, {**{k: entry[k] for k in ("module", "page", "tab", "route", "state", "why", "note", "times_and_versions")}, "exported_at": now.isoformat(timespec="seconds"), "session": clock["last_session"], "data": {a: r.get("data", {"error": r.get("error")}) for a, r in answers.items()}})
        complete += ["", f"## {p.page}" + (f": {p.tab}" if p.tab else ""), "", f"Page `/{p.route}`. State: **{state}**" + (f" ({why})" if why else "") + f". {p.note}".rstrip(" ."), *([f"Times and versions: {', '.join(f'{k} {v}' for k, v in seen.items())}"] if seen else [])]
        for a, r in answers.items():
            complete += ["", f"### {a}", *(WR.words(r["data"]) if "data" in r else [f"Not available: {r['error']}"])]
        for a, r in answers.items():
            for n, rows in WR.tables(r.get("data")).items():
                g = tmp / "tables" / (WR.slug(a.replace("/api/", ""), n) + ".csv")
                if not g.exists():
                    g.write_text(WR.as_csv(rows))
    faults = []
    try:
        records, page = whole_records(data_dir)
        (tmp / "opportunity_registry.jsonl").write_text("".join(json.dumps(CL.clean(r), default=str, allow_nan=False) + "\n" for r in records))
        WR.dump(tmp / "strategy_evidence.json", CL.clean(page["evidence"] | {"changes": page["changes"]}))
        WR.dump(tmp / "opportunity_outcomes.json", CL.clean({"look_back": page["review"], "states": page["states"], "missed_evenings": page["missed"], "board_followed_trades": (got.get("/api/board", {}).get("data") or {}).get("paper"), "practice": got.get("/api/practice", {}).get("data"), "news_trades": plan.get("news_summary"), "predicted": (got.get("/api/predictions", {}).get("data") or {}).get("record")}))
    except (OSError, ValueError, KeyError) as e:
        faults.append(f"The register of opportunities could not be read: {type(e).__name__}")
        records, page = [], {}
        (tmp / "opportunity_registry.jsonl").write_text("")
        WR.dump(tmp / "strategy_evidence.json", {"error": faults[-1]})
        WR.dump(tmp / "opportunity_outcomes.json", {"error": faults[-1]})
    d = lambda a: got.get(a, {}).get("data") or {}
    morning = d("/api/morning")
    WR.dump(tmp / "market_context.json", {"clock": clock, "market_state": d("/api/intel").get("market"), "board_regime": d("/api/board").get("regime"), "system_regime": d("/api/system").get("regime"), "macro": morning.get("macro"), "macro_is_of": {k: morning.get(k) for k in ("today", "last_session")}, "sectors": d("/api/intel").get("sectors"), "industries": d("/api/intel").get("industries")})
    WR.dump(tmp / "data_quality.json", {"freshness": d("/api/freshness"), "jobs": d("/api/jobs"), "checks": d("/api/data-health"), "options": page.get("options"), "limits": WR.part(d("/api/big-moves"), ("database", "what", "living_only")), "register_modules": page.get("modules"), "register_faults": page.get("faults")})
    board = d("/api/board")
    WR.dump(tmp / "portfolio_summary.json", {"real_money": "None. The platform holds no account, order or balance of a broker.", "shorts": page.get("shorts"), "simulated_accounts_of_the_board": {k: board[k] for k in ("desk", "accounts", "portfolio", "shadow", "followed", "paper") if k in board}, "daily_book": WR.part(d("/api/book"), ("as_of", "status", "live", "hedge", "daily")), "index_portfolios": d("/api/portfolio"), "practice": d("/api/practice")})
    (tmp / "platform_output_complete.md").write_text("\n".join([f"# Everything the platform shows, {clock['today']}", "", f"{clock['words']} {len(PG.PAGES)} pages and tabs. Long tables show their first {WR.ROWS} rows here; the whole is in `module_outputs/` and `tables/`.", *complete]) + "\n")
    (tmp / "platform_summary.md").write_text(summary(clock, inventory, page, got, records))
    if shots:
        faults += pictures(tmp, url)
    bad = [f"{f.relative_to(tmp)}: {x}" for f in tmp.rglob("*") if f.is_file() and f.suffix != ".png" for x in CL.scan(f.read_text(), settings_values())]
    if bad:
        raise SystemExit("Not exported: the check of the finished files found something that must not leave.\n" + "\n".join(bad[:10]))
    counts = {s: sum(i["state"] == s for i in inventory) for s in (WR.CAPTURED, WR.EMPTY, WR.FAILED)}
    (tmp / "README.md").write_text(readme(clock, counts, inventory, how))
    meta = {"snapshot": f"{final.parent.name}/{final.name}", "exported_at": now.isoformat(timespec="seconds"), "session": {k: clock[k] for k in ("today", "phase", "last_session", "next_session", "trading_day")}, "source": how, "code": commit(), "data": CL.clean(d("/api/meta")), "expected": len(inventory), **counts, "inventory": inventory, "not_read": PG.NOT_READ, "sample_tickers": tickers, "redactions": CL.REDACTIONS, "problems": faults, "register": {k: page.get(k) for k in ("as_of", "recorded", "recorded_at", "evenings", "missed")}, "opportunities": len(records), "strategies": len((page.get("evidence") or {}).get("strategies", {})), "seconds": round(time.time() - t0, 1), "files": WR.marks(tmp)}
    WR.dump(tmp / "manifest.json", meta)
    os.rename(tmp, final)
    print(f"{final}\n  {counts[WR.CAPTURED]} of {len(inventory)} pages and tabs captured, {counts[WR.EMPTY]} empty, {counts[WR.FAILED]} failed; {len(records)} opportunities; {meta['seconds']:.0f} s")
    for i in inventory:
        if i["state"] != WR.CAPTURED:
            print(f"  {i['page']}{': ' + i['tab'] if i['tab'] else ''}: {i['state']}, {i['why']}")
    return final


def fresh_day(d: dt.date) -> dt.date:
    from barstore.market_calendar import is_trading_day
    while not is_trading_day(d):
        d -= dt.timedelta(days=1)
    return d


def readme(clock: dict, counts: dict, inventory: list[dict], how: str) -> str:
    gaps = [f"- {i['page']}{': ' + i['tab'] if i['tab'] else ''}: {i['state']}, {i['why']}" for i in inventory if i["state"] != WR.CAPTURED or i["why"]]
    return "\n".join([
        "# Audit of the trading research platform", "", f"Snapshot of {clock['today']}. {clock['words']}", "",
        "The platform looks for stocks to buy and to sell short, tests the reasons for them, and follows them in simulation. It places no orders and holds no money. No strategy in it is proven.", "",
        "## Read in this order", "",
        "1. `platform_summary.md`: the state of everything on two pages.", "2. `strategy_evidence.json`: every strategy with its exact plan, what its own tests say, what tests of other plans say, and its record since it is written down before the open.", "3. `opportunity_registry.jsonl`: every opportunity of the evening, one a line, with reasons for and against, plan, borrow status, risk and state.",
        "4. `data_quality.json`, `market_context.json`, `portfolio_summary.json`, `opportunity_outcomes.json`.", "5. `platform_output_complete.md`: what every page and tab shows, in words and tables.", "6. `module_outputs/`: the same as JSON, a file a page or tab. `tables/`: every table as CSV.", "7. `manifest.json`: what was expected and what was captured, times, code version, and a fingerprint of every file.", "",
        "## Words", "",
        "- **Untested, researched, promising, inconclusive, rejected**: what tests of exactly this plan say. A test of another entry, exit, size or universe does not count and stands under `context`.", "- **Shadow, paper**: written down before every open and followed without or with simulated orders. **Validated**: nobody has this.", "- **early, late**: 2017 to 2020 and 2021 to 2026. Both had been looked at before, so neither is fresh proof.", "- **Rebuilt**: worked out afterwards for an evening that was missed. It never counts as a forward record.", "- **Borrow status** is a guess from short interest and trading. Nobody has confirmed a borrowing.", "- Shares are written as fractions: 0.05 is 5%.", "",
        "## What was captured", "", f"{counts[WR.CAPTURED]} of {len(inventory)} pages and tabs, {counts[WR.EMPTY]} had nothing to show, {counts[WR.FAILED]} failed. Source: {how}.", *(gaps or ["Nothing is missing."]), "",
        "## Left out on purpose", "", *[f"- {r}" for r in CL.REDACTIONS], "",
        "Prices, company figures, news and option data come from EODHD, Schwab, FINRA, FRED and public feeds under their own terms. This export holds results worked out from them, not the data itself. Ask before passing it on.", ""])


def summary(clock: dict, inventory: list[dict], page: dict, got: dict, records: list[dict]) -> str:
    d = lambda a: got.get(a, {}).get("data") or {}
    ev, sh, plan, fr = page.get("evidence") or {}, page.get("shorts") or {}, d("/api/plan"), d("/api/freshness")
    words = {k: v["name"] for k, v in (ev.get("words") or {}).items()}
    s = [f"# The platform on {clock['today']}", "", clock["words"], "", "## Is the data usable", ""]
    s += [f"- {x['name']}: {x['state']}. {x['words']}" for x in fr.get("sources", []) if not x["usable"]] or ["- Every output is of the session it should be of."]
    s += [f"- Outputs fit together: {'yes' if fr.get('compatible') else 'no, ' + str(fr.get('apart'))}", f"- Jobs with a problem: {fr.get('jobs_problem')}", "", "## Strategies by what their own tests say", ""]
    s += [f"- {words.get(k, k)}: {n}" for k, n in (ev.get("history") or {}).items()] + [f"- Validated going forward: {ev.get('validated')}", "", "## Opportunities", "", f"{len(records)} from {len({r['identity']['ticker'] for r in records})} stocks; written down before the open: {'yes' if page.get('recorded') else 'no'}. Evenings on record: {page.get('evenings')}; missed: {len(page.get('missed') or [])}.", ""]
    s += [f"- {k}: {n}" for k, n in (page.get("states") or {}).items()] + ["", "## Morning plan", ""]
    for side, k in (("Buy", "buys"), ("Short", "shorts")):
        s += [f"- {side} {c['ticker']} ({c.get('source')}), close {WR.cell(c.get('close'))}, hold {c.get('hold')} sessions" for c in plan.get(k) or []] or [f"- No {side.lower()} passed."]
    s += ["", "## Shorts: four different numbers", "", f"- Named: {sh.get('identified')}", f"- Shares probably easy to borrow (a guess): {sh.get('probably_easy')}; unknown: {sh.get('unknown')}; probably hard: {sh.get('hard')}; confirmed by a lender: {sh.get('confirmed')}", f"- Fills in simulation: {sh.get('modeled_fills')}", f"- Positions in simulated accounts: {sh.get('paper_positions')}; real positions: 0", f"- {sh.get('no_limit')}", "", "## Kinds of trader", ""]
    for t in page.get("traders") or []:
        a = t["sides"]
        s.append(f"- {t['name']} ({t['span']}): " + (f"nothing offered. {t['abstains_why']}" if t["abstains"] else f"{a['buy']['count']} buys, {a['short']['count']} shorts, {a['ask']['count']} shorts to ask a broker about"))
    b = page.get("summary") or {}
    s += ["", "## One stock in several places", "", f"{b.get('several')} stocks are named by more than one module, {b.get('both_sides')} on both sides: {b.get('conflict')} over the same stretch of time, {b.get('other_horizons')} over different ones.", "", "## Pages", ""]
    s += [f"- {i['page']}{': ' + i['tab'] if i['tab'] else ''}: {i['state']}{' (' + i['why'] + ')' if i['why'] else ''}" for i in inventory]
    return "\n".join(s) + "\n"


def pictures(folder: Path, url: str | None) -> list[str]:
    """One picture a page with Chrome without a window. A failure is a note, never an end."""
    chrome = next((c for c in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", shutil.which("google-chrome"), shutil.which("chromium")) if c and Path(c).exists()), None)
    if not chrome or not url:
        return ["Pictures: no Chrome or no running app"]
    (folder / "screenshots").mkdir()
    out = []
    for r in dict.fromkeys(p.route for p in PG.PAGES):
        if r in ("ideas", "live", "morning", "jobs"):                                                  # the user's own list, watchlist and the login of the data account: a picture cannot be cleaned
            continue
        f = folder / "screenshots" / f"{r or 'today'}.png"
        try:
            subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=1400,2400", "--virtual-time-budget=9000", f"--user-data-dir={folder / 'screenshots' / '.profile'}", f"--screenshot={f}", f"{url}/{r}"], capture_output=True, timeout=45)
        except (OSError, subprocess.SubprocessError):
            pass
        if not f.exists():
            out.append(f"Picture of /{r} failed")
    shutil.rmtree(folder / "screenshots" / ".profile", ignore_errors=True)
    return out


if __name__ == "__main__":
    a = argparse.ArgumentParser(description="Write everything the platform shows into a dated folder.")
    a.add_argument("--target", default=str(ROOT.parent / "audit_exports"))
    a.add_argument("--url", default="http://localhost:8001")
    a.add_argument("--shots", action="store_true")
    o = a.parse_args()
    main(os.environ.get("BARSTORE_DATA_DIR", str(ROOT / "data")), Path(o.target), o.url, shots=o.shots)

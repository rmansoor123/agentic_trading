# scripts/backup_data.py
"""Back up what cannot be downloaded again (no prices, no API keys, no Schwab login).

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/backup_data.py [--verify]

  daily/<date>.zip   the trade log, lead history, Daily Book record and settings. The last 14
                     days are kept, plus the first of every month.
  archive/           files that only accumulate (option chains, research runs, off-exchange
                     volume, macro history, headlines). Copied when changed, never deleted.

Destination: BARSTORE_BACKUP_DIR, default ~/AgenticTradingBackups. Every new zip is reopened and
its tables read before older ones are pruned. --verify re-checks the newest zip only.

To restore: stop the app, unzip a daily into data/, and copy archive/ over data/.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import os
import shutil
import sys
import tempfile
import time
import zipfile

import duckdb
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore import job_status                                   # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IDEAS = "ideas.duckdb"
DAILY = [IDEAS, "Opportunity List.xlsx", "live_watchlist.json", "lead_journal.parquet",
         "practice_log.parquet", "screens_log.parquet", "practice_plans_log.parquet", "practice_borrow.json", "plan_log.parquet", "news_trades_log.parquet", "opportunity/journal.parquet", "opportunity/considered.parquet", "opportunity/opportunities.parquet", "opportunity/plans.parquet", "opportunity/outcomes.parquet", "opportunity/evenings.jsonl", "opportunity/quant/picks.parquet", "opportunity/quant/results.parquet", "opportunity/quant/bench.parquet", "opportunity/quant/evenings.jsonl", "opportunity/quant/accounts.parquet", "opportunity/board/leads.parquet", "opportunity/board/picks.parquet", "opportunity/board/ends.parquet", "opportunity/board/moves.parquet", "opportunity/board/evenings.jsonl", "book/scores_live.parquet", "opportunity/lab/runs.jsonl",
         "lead_outcomes.parquet", "backfilled_leads.parquet", "intraday_leads.parquet",
         "book/journal.parquet", "book/recorded.parquet", "book/track.parquet", "book/live_meta.json",
         "options/summary.parquet", "health/profiles.parquet", "eod_arrival.jsonl", "rk/live.parquet"]
ARCHIVE = ["opportunity/daily", "opportunity/quant/scores", "opportunity/quant/scores_add", "opportunity/board/engines", "opportunity/board/paper", "opportunity/board/reports", "opportunity/board/regimes", "opportunity/registry", "opportunity/shadow_seed", "repairs", "options/chains", "options/oi", "book/runs", "lab", "lab_large",
           "flow/offexchange_weekly.parquet", "flow/runs", "news",
           "macro/markets.parquet", "macro/cds.parquet", "macro/company_cds.parquet", "macro/mornings"]
REQUIRED = [IDEAS, "lead_journal.parquet"]
KEEP_DAILY = 14


def copy_ideas(src: str, dst: str, tries: int = 5, pause: float = 1.0) -> int:
    """Copy the trade log while the app may be using it: accept only a copy that opens and
    whose source did not change meanwhile. Returns its number of ideas."""
    error: Exception | None = None
    for i in range(tries):
        if i:
            time.sleep(pause)
        before = os.stat(src)
        for ext in ("", ".wal"):
            if os.path.exists(dst + ext):
                os.remove(dst + ext)
            if os.path.exists(src + ext):
                shutil.copy2(src + ext, dst + ext)
        after = os.stat(src)
        if (before.st_mtime_ns, before.st_size) != (after.st_mtime_ns, after.st_size):
            error = RuntimeError("the trade log kept changing")
            continue
        try:
            return count_ideas(dst)
        except duckdb.Error as e:
            error = e
    raise RuntimeError(f"could not take a readable copy of {IDEAS}: {error}")


def count_ideas(path: str) -> int:
    """Opens the copy (folding in any write-ahead file) and counts the ideas."""
    with duckdb.connect(path) as con:
        n = con.execute("select count(*) from ideas").fetchone()[0]
        con.execute("checkpoint")
    return int(n)


def check_zip(path: str) -> dict:
    """Reopen a backup and read every table in it. Raises when anything is unreadable."""
    rows = {}
    with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory() as tmp:
        bad = z.testzip()
        if bad:
            raise RuntimeError(f"{bad} is damaged in {path}")
        for name in z.namelist():
            if name.endswith(".parquet"):
                rows[name] = len(pd.read_parquet(io.BytesIO(z.read(name))))
            elif name == IDEAS:
                rows[name] = count_ideas(z.extract(name, tmp))
    missing = [r for r in REQUIRED if r not in rows]
    if missing:
        raise RuntimeError(f"{path} has no {', '.join(missing)}")
    return rows


def write_daily(data_dir: str, dest: str, day: str) -> tuple[str, dict]:
    folder = os.path.join(dest, "daily")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{day}.zip")
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(path + ".tmp", "w", zipfile.ZIP_DEFLATED) as z:
            for rel in DAILY:
                src = os.path.join(data_dir, rel)
                if not os.path.exists(src):
                    continue
                if rel == IDEAS:
                    copy = os.path.join(tmp, IDEAS)
                    copy_ideas(src, copy)
                    src = copy
                z.write(src, rel)
    rows = check_zip(path + ".tmp")
    os.replace(path + ".tmp", path)
    return path, rows


def _digest(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def sync_archive(data_dir: str, dest: str) -> int:
    """Copy new or changed files; nothing in the archive is ever deleted."""
    copied = 0
    for rel in ARCHIVE:
        top = os.path.join(data_dir, rel)
        files = [top] if os.path.isfile(top) else \
            [os.path.join(d, f) for d, _, fs in os.walk(top) for f in fs if not f.endswith(".tmp")]
        for src in files:
            dst = os.path.join(dest, "archive", os.path.relpath(src, data_dir))
            a = os.stat(src)
            if os.path.exists(dst):
                b = os.stat(dst)
                if (a.st_size, int(a.st_mtime)) == (b.st_size, int(b.st_mtime)):
                    continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst + ".tmp")
            if _digest(src) != _digest(dst + ".tmp"):
                raise RuntimeError(f"copy of {src} does not match")
            os.replace(dst + ".tmp", dst)
            copied += 1
    return copied


def prune(dest: str) -> list[str]:
    """Drop dailies older than the newest KEEP_DAILY, except the first of each month."""
    folder = os.path.join(dest, "daily")
    days = sorted(f[:-4] for f in os.listdir(folder) if f.endswith(".zip") and _is_day(f[:-4]))
    firsts = {min(d for d in days if d[:7] == m) for m in {d[:7] for d in days}}
    gone = [d for d in days[:-KEEP_DAILY] if d not in firsts]
    for d in gone:
        os.remove(os.path.join(folder, f"{d}.zip"))
    return gone


def _is_day(s: str) -> bool:
    try:
        return dt.date.fromisoformat(s).isoformat() == s
    except ValueError:
        return False


def run(data_dir: str, dest: str, day: str | None = None, progress=print) -> dict:
    now = dt.datetime.now(dt.timezone.utc)
    if os.path.realpath(dest).startswith(os.path.realpath(data_dir) + os.sep):
        raise RuntimeError("the backup folder must not be inside the data folder")
    day = day or dt.date.today().isoformat()
    path, rows = write_daily(data_dir, dest, day)
    copied = sync_archive(data_dir, dest)
    gone = prune(dest)
    out = {"finished_at": now.isoformat(timespec="seconds"), "file": path, "ideas": rows[IDEAS],
           "leads": rows["lead_journal.parquet"], "bytes": os.path.getsize(path)}
    job_status.record(data_dir, "backup", out)
    progress(f"backup {path}: {out['bytes'] / 1e6:.1f} MB, {rows[IDEAS]:,} ideas, "
             f"{rows['lead_journal.parquet']:,} leads; {copied} archive files copied, {len(gone)} old backups removed")
    return out


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    dest = os.path.expanduser(os.environ.get("BARSTORE_BACKUP_DIR") or "~/AgenticTradingBackups")
    if "--verify" in sys.argv[1:]:
        newest = max(f for f in os.listdir(os.path.join(dest, "daily")) if f.endswith(".zip"))
        for name, n in check_zip(os.path.join(dest, "daily", newest)).items():
            print(f"{newest}  {name}: {n:,} rows")
        return 0
    run(data_dir, dest)
    return 0


if __name__ == "__main__":
    sys.exit(main())

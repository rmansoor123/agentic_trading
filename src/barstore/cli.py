import argparse
import sys
from datetime import datetime, timezone

from .config import load_config
from .store.barstore import BarStore
from .validate.validator import QualityValidator
from .adapters.eodhd import EODHDAdapter
from .ingest.ingestor import Ingestor


def cmd_validate(data_dir: str, max_daily_return: float, now: str) -> int:
    store = BarStore(data_dir)
    bars = store._read_table("bars")
    actions = store._read_table("corporate_actions")
    report = QualityValidator(max_daily_return=max_daily_return).validate(bars, actions)
    if report.quarantined:
        print(f"Quarantined {len(report.quarantined)} ticker(s):")
        for t, reason in report.quarantined.items():
            print(f"  {t}: {reason}")
    if report.passed:
        store.mark_validated(now)
        print(f"Validation passed. Store marked usable at {now}.")
        return 0
    print("Validation FAILED (fatal). Store not marked usable.")
    return 1


def cmd_inspect(data_dir: str) -> int:
    meta = BarStore(data_dir).store_meta()
    print("BarStore metadata:")
    for k, v in meta.items():
        print(f"  {k}: {v}")
    if meta.get("survivorship_biased"):
        print("\n  ⚠️  SURVIVORSHIP-BIASED — backtest results will be optimistic (REQ-5.4)")
    return 0


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="barstore")
    p.add_argument("--config", default="config.yaml")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate")
    sub.add_parser("inspect")
    sub.add_parser("ingest")
    args = p.parse_args(argv)
    cfg = load_config(args.config)

    if args.cmd == "validate":
        return cmd_validate(cfg.data_dir, cfg.validation.get("max_daily_return", 0.5), _now())
    if args.cmd == "inspect":
        return cmd_inspect(cfg.data_dir)
    if args.cmd == "ingest":
        print("ingest: see end-to-end flow; wire universe download + Ingestor.run here")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())

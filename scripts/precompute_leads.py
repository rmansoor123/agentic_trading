"""Generate bucket leads from metrics.parquet -> data/leads_by_bucket.parquet.

Runs nightly after precompute_metrics. Free — no API calls.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_leads.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pandas as pd                                       # noqa: E402

from barstore.config import load_config                   # noqa: E402
from barstore.leads import RiskBudget, generate           # noqa: E402
from barstore.setups.micro_swing import PullbackInUptrend   # noqa: E402
from barstore.setups.overnight import (OversoldBounce,       # noqa: E402
                                       StrongCloseContinuation)
from barstore.setups.swing import (MomentumContinuation,     # noqa: E402
                                   BaseBreakout)
from barstore.scoring.horizon_models import (MODEL_SPECS,    # noqa: E402
                                             DEFAULT_WEIGHTS)
from barstore.store.barstore import BarStore              # noqa: E402
from barstore.neutralize import classify_regimes         # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_CONFIG = os.path.join(ROOT, "config.yaml")
_HISTORY_BARS = 400

# Which setups run for which bucket. Buckets 5-7 use composite scoring, not setups,
# and are added when that model exists.
SETUPS_BY_BUCKET = {
    2: [OversoldBounce(), StrongCloseContinuation()],
    3: [PullbackInUptrend()],
    4: [MomentumContinuation(), BaseBreakout()],
}

# Buckets 5-7 rank the universe instead of detecting patterns — see horizon_models.
MODELS_BY_BUCKET = {b: (MODEL_SPECS[b], DEFAULT_WEIGHTS[b]) for b in (5, 6, 7)}


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    t0 = time.time()
    cfg = load_config(_CONFIG)
    leads_cfg = getattr(cfg, "leads", None) or {}
    risk_cfg = leads_cfg.get("risk", {}) or {}
    params_by_bucket = {int(k): v for k, v in (leads_cfg.get("buckets", {}) or {}).items()}

    budget = RiskBudget(
        equity=risk_cfg.get("account_equity"),
        risk_per_trade_pct=float(risk_cfg.get("risk_per_trade_pct", 0.01)),
        max_position_pct=float(risk_cfg.get("max_position_pct", 0.20)),
        max_positions=int(risk_cfg.get("max_positions", 10)),
        max_per_sector=int(risk_cfg.get("max_per_sector", 3)),
    )
    if budget.equity is None:
        print("NOTE: leads.risk.account_equity not set — leads will carry entry/stop/"
              "target and R:R but no share count. Set it in config.yaml to size them.")

    metrics_path = os.path.join(data_dir, "metrics.parquet")
    if not os.path.exists(metrics_path):
        print("ERROR: metrics.parquet missing — run scripts/precompute_metrics.py first")
        return 1
    metrics = pd.read_parquet(metrics_path)
    as_of = str(metrics["as_of"].iloc[0]) if len(metrics) else ""

    store = BarStore(data_dir)
    bars = store._read_table("bars")
    bars = (bars[bars["ticker"].isin(set(metrics["ticker"]))]
            .sort_values(["ticker", "date"])
            .groupby("ticker", sort=False).tail(_HISTORY_BARS))
    by_ticker = {t: g.reset_index(drop=True) for t, g in bars.groupby("ticker", sort=False)}

    # Today's market state decides conditional factor orientations.
    regime = None
    try:
        bench = store.benchmark("0000-01-01", "9999-12-31", as_of="9999-12-31")
        if not bench.empty:
            r = classify_regimes(bench)
            regime = str(r.iloc[-1]["regime"])
            print(f"market regime: {regime}  (as of {r.iloc[-1]['date']})")
    except Exception as e:                                   # noqa: BLE001
        print(f"regime unavailable ({e}) — using base orientations")

    print(f"scanning {len(metrics)} tickers: "
          f"{sum(len(v) for v in SETUPS_BY_BUCKET.values())} setups, "
          f"{len(MODELS_BY_BUCKET)} composite models...")
    df = generate(metrics, by_ticker, SETUPS_BY_BUCKET, params_by_bucket, budget,
                  as_of=as_of, top_n=int(leads_cfg.get("top_n", 25)),
                  models_by_bucket=MODELS_BY_BUCKET, regime=regime)

    out = os.path.join(data_dir, "leads_by_bucket.parquet")
    df.to_parquet(out, index=False)
    print(f"wrote {len(df)} leads -> {out} ({time.time() - t0:.0f}s)")
    for b, g in df.groupby("bucket"):
        rr = g["rr"].median()
        print(f"  bucket {b} ({g['bucket_name'].iloc[0]}): {len(g)} leads, median R:R {rr:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

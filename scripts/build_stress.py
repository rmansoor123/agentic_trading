"""How every stock moved in the sell-offs of trade/risk.py, for the stress tests of the board: DATA/opportunity/stress.parquet. A fixed past, needed once. No calls.
    build_stress.py DATA"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from barstore.trade import risk as K  # noqa: E402

data = Path(sys.argv[1])
x = K.past_moves(data / "testset/bars.parquet")
f = data / "opportunity/stress.parquet"
x.rename_axis("ticker").reset_index().to_parquet(str(f) + ".tmp", index=False)
os.replace(str(f) + ".tmp", f)
print(len(x), x.notna().sum().to_dict(), x.loc["SPY"].round(3).to_dict())

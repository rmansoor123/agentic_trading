"""Big moves over five horizons and two kinds of size, potential and direction apart (rules in barstore/opportunity/waves.py). Writes src/barstore/opportunity/waves.json.
  .venv/bin/python scripts/run_wave_study.py [data/opportunity]"""
import json
import os
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
sys.path.insert(0, os.environ.get("ENGINE_SRC") or str(Path(__file__).resolve().parents[1] / "src"))
from barstore.opportunity import store, waves as W  # noqa: E402

t0, root = time.time(), Path(sys.argv[1] if len(sys.argv) > 1 else "data/opportunity")
rows = W.study(W.sample(root))
Path(W.__file__).with_name("waves.json").write_text(json.dumps({"built": store.meta(root).get("last"), "rows": rows}, indent=1))
for r in rows:
    c = r["check"]
    print(r["h"], r["size"], "moved", c["moved"], "top tenth", c["top"], "plain", c["top_plain"], "| potential", c["potential"]["mean"], "plain", c["plain"]["mean"], "| direction", c["direction"], "|", c["lists"], r["shown"])
print(round(time.time() - t0), "s")

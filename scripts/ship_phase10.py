"""Keep what the pages need of the phase 10 studies with the code: src/barstore/registry/study10.json. No calls.
    ship_phase10.py OUT SECOND
OUT and SECOND are two independent runs; nothing is kept unless they are the same byte for byte."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORDS = ROOT / "src/barstore/registry/study10_words.json"                      # written by hand after the results, in plain words


def main(out: Path, second: Path) -> None:
    differ = [n for n in ("order", "index", "early", "study10") if (out / f"{n}.json").read_bytes() != (second / f"{n}.json").read_bytes()]
    if differ:
        raise SystemExit(f"two runs disagree, nothing kept: {', '.join(differ)}")
    d = json.loads((out / "study10.json").read_text())
    d["words"] = json.loads(WORDS.read_text())
    f = ROOT / "src/barstore/registry/study10.json"
    f.write_text(json.dumps(d, separators=(",", ":"), allow_nan=False))
    print(f"kept {f.stat().st_size // 1024} KB, {sum(h['holds'] for h in d['hypotheses'])} of {len(d['hypotheses'])} held")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:3]))

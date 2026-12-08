"""Play pairs [lo, hi) of a harness match (same pair seeds as harness.cli) and write JSONL summaries."""
import json, sys, os
from dataclasses import asdict
sys.path.insert(0, os.getcwd())
from harness.match import _play_task, pair_seeds
a, b, seed, lo, hi, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
with open(out, "a") as fh:
    for pair in range(lo, hi):
        sa, sb = pair_seeds(seed, pair)
        for color in ("white", "black"):
            s = _play_task((a, b, pair, color, sa, sb, 1000, None, True))
            fh.write(json.dumps(asdict(s)) + "\n"); fh.flush()
            print(pair, color, s.result, s.reason, flush=True)

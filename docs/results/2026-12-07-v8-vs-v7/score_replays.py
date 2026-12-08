"""Score a folder of harness replays (pairNNNNN_a{white,black}.json), complete pairs only."""
import json, sys, math
from pathlib import Path
from collections import defaultdict
d = Path(sys.argv[1]); rows = defaultdict(dict)
for p in sorted(d.glob("pair*_a*.json")):
    pair = int(p.name[4:9]); color = "white" if "awhite" in p.name else "black"
    r = json.loads(p.read_text())
    pts = 0.5 if r["result"] == "1/2-1/2" else (1.0 if (r["result"] == "1-0") == (color == "white") else 0.0)
    rows[pair][color] = (pts, r["result"], r["reason"], r["plies"])
full = {k: v for k, v in rows.items() if len(v) == 2}
pts = [x[0] for v in full.values() for x in v.values()]
n = len(pts); s = sum(pts) / n; z = 1.96
c = (s + z*z/(2*n)) / (1 + z*z/n); h = z*math.sqrt(s*(1-s)/n + z*z/(4*n*n)) / (1 + z*z/n)
print(f"{d}: pairs {len(full)}, games {n}, W/D/L {pts.count(1.0)}/{pts.count(0.5)}/{pts.count(0.0)}, score {s:.3f} [{c-h:.3f}, {c+h:.3f}]")

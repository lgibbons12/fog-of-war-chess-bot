"""Score the Azure oracle suite: each agent vs harness-only oracle_attacker (ADR 0038), both colors.

python docs/results/2026-12-08-oracle-suite/score.py docs/results/2026-12-08-oracle-suite/raw
"""
import json, sys, collections, math, os
W = sys.argv[1]
S = json.load(open(os.path.join(W, "shards.json")))
agg = collections.defaultdict(lambda: [0.0, 0, 0, 0.0, 0.0])
for s in S:
    p = os.path.join(W, f"shard{s['index']:03d}.jsonl")
    if not os.path.exists(p):
        agg[s["a"]][2] += 2 * (s["hi"] - s["lo"]); continue
    for l in open(p, encoding="utf-8-sig", errors="replace"):
        l = l.strip().strip("\x00")
        if not l.startswith("{"): continue
        try: r = json.loads(l)
        except ValueError: continue
        if r["result"] == "*": agg[s["a"]][2] += 1; continue
        aw = r["a_color"] == "white"
        sc = 0.5 if r["result"] == "1/2-1/2" else (1.0 if (r["result"] == "1-0") == aw else 0.0)
        a = agg[s["a"]]; a[0] += sc; a[1] += 1; a[3] = max(a[3], r.get("a_think_max", 0)); a[4] += r.get("a_think_total", 0) / max(r["plies"] / 2, 1)
print("agent vs oracle_attacker: score / games, 95% normal CI, missing games, max move s, mean s/move")
for k, (p, n, f, mx, mean) in sorted(agg.items(), key=lambda kv: -kv[1][0] / max(kv[1][1], 1)):
    m = p / n; h = 1.96 * math.sqrt(m * (1 - m) / n)
    print(f"  {k:22s} {p:4.1f}/{n:<3d} = {m:.3f} [{max(0,m-h):.3f}, {min(1,m+h):.3f}]  missing {f}  max {mx:.1f}s  mean {mean/n:.2f}s")

import json, sys, statistics as st, collections
def load(f): return {json.loads(l)["game"]: json.loads(l) for l in open(f)}
A = load("/tmp/ha/rw/K1.jsonl"); B = load("/tmp/ha/rw/K10.jsonl")
G = sorted(set(A) & set(B))
for name, D in (("today (newest snapshot only)", A), ("rewind up to 10 snapshots, 2 s budget", B)):
    R = [D[g] for g in G]; rows = [r for x in R for r in x["rows"]]
    s = lambda k: sum(x[k] for x in R)
    print(f"\n{name}: {len(G)} games | collapses {s('depletions')} | step-back ok {s('stepbacks')} (of which deeper rewinds {s('rewinds')}) | full rebuilds {s('rebuilds')} | update mean {1000*st.mean(x['upd_mean'] for x in R):.0f} ms, max {max(x['upd_max'] for x in R):.1f} s, games with an update > 3 s: {sum(x['upd_max']>3 for x in R)}")
    dep = [d for x in R for d in x["rewind_plies"]]
    if dep: print(f"  rewinds went back {st.median(dep)} plies (median), max {max(dep)}")
    by = collections.defaultdict(list)
    for r in rows:
        if "best" in r: by[r["kind"]].append(r)
    for k in ("normal", "stepped_back", "rewound", "rebuilt"):
        L = by.get(k)
        if L: print(f"  {k:12s} {len(L):5d} moves: true board held {sum(r['exact'] for r in L)/len(L):5.1%} | best board right on {st.mean(r['best'] for r in L):.0%} of hidden pieces | typical (weighted) board {st.mean(r['mean'] for r in L):.0%}")
    rec = collections.defaultdict(list)
    for r in rows:
        if "best" in r and r["since_rebuild"] is not None and r["since_rebuild"] <= 6: rec[r["since_rebuild"]].append(r["mean"])
    print("  typical board accuracy N of our moves after a rebuild: " + ", ".join(f"{k}: {st.mean(v):.0%}" for k, v in sorted(rec.items())))

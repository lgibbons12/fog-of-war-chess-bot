import json, sys, glob, statistics as st
for f in sorted(glob.glob("/tmp/ha/br/*.jsonl")):
    R = [json.loads(l) for l in open(f)]
    if not R: continue
    mid = [r for r in R if r["ply"] >= 20]
    nonempty = [r for r in R if not r["depleted"]]
    print(f"\n{f.split('/')[-1]}: {len(R)} decisions, {len(set(r['game'] for r in R))} games")
    print(f"  list empty at decision: {sum(r['depleted'] for r in R)/len(R):.1%}   (ply>=20: {sum(r['depleted'] for r in mid)/max(len(mid),1):.1%})")
    print(f"  true board in list: {sum(r['exact'] for r in R)/len(R):.1%}   (ply>=20: {sum(r['exact'] for r in mid)/max(len(mid),1):.1%})")
    print(f"  games ever empty: {len({r['game'] for r in R if r['depleted']})}  deadline hits: {sum(r['deadline_hit'] for r in R)}  update s median {st.median(r['secs'] for r in R):.3f} p95 {sorted(r['secs'] for r in R)[int(.95*len(R))]:.3f} max {max(r['secs'] for r in R):.2f}")
    if nonempty: print(f"  best board's enemy pieces placed right (median): {st.median(r['best'] for r in nonempty):.0%}; average board: {st.median(r['mean'] for r in nonempty):.0%}")
    ref = [r for r in R if r["refilled"] > 0]
    pure = [r for r in ref if r["n"] == r["refilled"]]
    if ref:
        print(f"  refill events: {len(ref)} (list was empty before: {len(pure)})")
        for name, S in (("all refills", ref), ("refills from empty", pure)):
            if S: print(f"   {name}: true board among boards {sum(r['exact'] for r in S)/len(S):.0%}; best board places {st.median(r['best'] for r in S):.0%} of enemy pieces right (median; worst {min(r['best'] for r in S):.0%}); average board {st.median(r['mean'] for r in S):.0%}; hidden enemy pieces median {st.median(r['hidden_enemy'] for r in S)}")
        # what happens after a refill: fraction of later decisions where list non-empty and true board present

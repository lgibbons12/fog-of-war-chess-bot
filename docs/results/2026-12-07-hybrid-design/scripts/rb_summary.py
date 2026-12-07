import json, glob
for f in sorted(glob.glob("/tmp/ha/rb/*.jsonl")):
    R = [json.loads(l) for l in open(f)]
    if not R: continue
    s = lambda k: sum(r[k] or 0 for r in R)
    dep, ok, reb, rf = s("depletions"), s("stepback_ok"), s("rebuilds"), s("rebuild_failures")
    print(f"{f.split('/')[-1]}: {len(R)} games, {s('decisions')} our moves | collapses {dep} ({dep/len(R):.1f}/game) | step-back worked {ok} | rebuilt from scratch {reb} ({reb/len(R):.1f}/game) | rebuild failed {rf} | "
          f"true board held {s('exact')/s('decisions'):.1%} of moves | best board places {s('hidden_hits')/s('hidden_tot'):.0%} of hidden enemy pieces | update mean {sum(r['upd_mean'] for r in R)/len(R)*1000:.0f} ms, max {max(r['upd_max'] for r in R):.2f} s | games where step-back worked at least once {sum(1 for r in R if r['stepback_ok'])}")

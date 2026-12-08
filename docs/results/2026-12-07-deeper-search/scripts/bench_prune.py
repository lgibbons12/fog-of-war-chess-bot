"""How often would a pruned root have been the unpruned search's choice? (fixed depth 3, single core)"""
import pickle, sys, time
from bot import deep_search as ds
cap = pickle.load(open(sys.argv[1], "rb"))[:: int(sys.argv[2])]
n = hit = pruned_total = roots_total = 0; t_see = 0.0
for c in cap:
    a = ds.search(c["boards"], c["roots"], c["side"], deadline=time.perf_counter() + 1000, max_depth=3, prune=True)
    b = ds.search(c["boards"], c["roots"], c["side"], deadline=time.perf_counter() + 1000, max_depth=3, prune=False)
    n += 1; pruned_total += a.pruned; roots_total += len(c["roots"])
    if b.move in a.pruned_moves: hit += 1; print("pruned best:", c["side"], b.move, a.move)
    t = time.perf_counter()
    for bd in c["boards"]:
        for m in c["roots"]: ds.see_move(bd, m)
    t_see += time.perf_counter() - t
print(f"positions={n} roots={roots_total} pruned={pruned_total} ({100*pruned_total/roots_total:.0f}%) pruned_was_best={hit} see_ms_per_position={1000*t_see/n:.1f}")

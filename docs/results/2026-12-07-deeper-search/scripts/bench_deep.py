import pickle, sys, time, random, statistics
from bot import deep_search as ds
cap = pickle.load(open(sys.argv[1], "rb"))[:: int(sys.argv[2])]
budget = float(sys.argv[3]); par = len(sys.argv) > 4 and sys.argv[4] == "par"
helper = None
if par:
    from bot.deep_worker import SearchHelper
    helper = SearchHelper()
maxel = 0; depths = []; nodes = 0; tt = 0; prunes = 0
for c in cap:
    rng = random.Random(); rng.setstate(c["rng_state"])
    boards = c["boards"]
    t = time.perf_counter()
    r = ds.search(boards, c["roots"], c["side"], deadline=t + budget, helper=helper)
    el = time.perf_counter() - t; maxel = max(maxel, el); tt += el; nodes += r.nodes; depths.append(r.depth); prunes += r.pruned
print(f"maxel={maxel:.2f} positions={len(cap)} budget={budget}s par={par} time={tt:.1f}s nodes={nodes} knodes/s={nodes/tt/1000:.1f} depth mean={statistics.mean(depths):.2f} dist={sorted(collections.Counter(depths).items()) if False else ''} pruned_roots={prunes}")
import collections; print(sorted(collections.Counter(depths).items()))

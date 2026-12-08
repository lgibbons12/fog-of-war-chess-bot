import pickle, sys, time
from bot import deep_search as ds
from bot.deep_worker import SearchHelper
cap = pickle.load(open(sys.argv[1], "rb"))[:: int(sys.argv[2])]
D = int(sys.argv[3]); helper = SearchHelper()
for name, h in (("single", None), ("two-core", helper)):
    t = time.perf_counter(); same = 0; res = []
    for c in cap:
        r = ds.search(c["boards"], c["roots"], c["side"], deadline=time.perf_counter() + 1000, helper=h, max_depth=D)
        res.append(r.move)
    print(name, f"depth={D} wall={time.perf_counter()-t:.1f}s", flush=True)
    if name == "single": base = res
    else: print("same moves:", sum(a == b for a, b in zip(base, res)), "/", len(res))

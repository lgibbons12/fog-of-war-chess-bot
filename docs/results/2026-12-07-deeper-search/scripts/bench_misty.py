import pickle, sys, time, random, cProfile, pstats
from bot.misty_search import search
from bot.misty_scout import load_profile
cap = pickle.load(open(sys.argv[1], "rb"))[:: int(sys.argv[2])]
prof = load_profile()
def run():
    tot_t = tot_e = tot_n = 0; depths = []
    for c in cap:
        rng = random.Random(); rng.setstate(c["rng_state"])
        boards = c["boards"]
        if len(boards) > 8: boards = rng.sample(boards, 8)
        t = time.perf_counter()
        r = search(boards, c["roots"], c["side"], rng, deadline=t + 100, max_expansions=240,
                   opponent_profile=prof.weights)
        tot_t += time.perf_counter() - t; tot_e += r.expansions; tot_n += r.nodes; depths.append(r.max_depth)
    print(f"positions={len(cap)} time={tot_t:.1f}s exp={tot_e} nodes={tot_n} ms/exp={1000*tot_t/max(1,tot_e):.2f} us/node={1e6*tot_t/tot_n:.1f} meandepth={sum(depths)/len(depths):.2f}")
if len(sys.argv) > 3:
    cProfile.run("run()", "/tmp/ds/misty.prof"); pstats.Stats("/tmp/ds/misty.prof").sort_stats("tottime").print_stats(25)
else: run()

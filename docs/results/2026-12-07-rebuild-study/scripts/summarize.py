"""Summarize rebuild_study runs over the games common to all given files.

usage: summarize.py RUN1.jsonl RUN2.jsonl ...
"""
import json, sys, statistics as st, collections, os


def load(f):
    return {json.loads(l)["game"]: json.loads(l) for l in open(f)}


runs = {os.path.basename(f)[:-6]: load(f) for f in sys.argv[1:]}
G = sorted(set.intersection(*(set(d) for d in runs.values())))
print(f"{len(G)} games common to all runs\n")
print(f"{'variant':14s} {'collapse':>8s} {'stepbk':>6s} {'ladder':>6s} {'histRB':>6s} {'unifRB':>6s} | "
      f"{'after-recovery moves':>20s} {'true%':>6s} {'best%':>6s} {'typ%':>5s} | {'typ% +3 mv':>10s} | "
      f"{'all moves typ%':>14s} | {'upd ms':>6s} {'max s':>5s} {'>1s':>4s} {'>1.5s':>5s}")
for name, D in runs.items():
    R = [D[g] for g in G]
    s = lambda k: sum(x[k] for x in R)
    rows = [r for x in R for r in x["rows"] if "best" in r]
    rec = [r for r in rows if r["kind"] in ("rebuilt", "history_rebuilt", "ladder")]
    later = [r for r in rows if r["since_rebuild"] is not None and 1 <= r["since_rebuild"] <= 3]
    allm = [r["mean"] for r in rows]
    allrows = [r for x in R for r in x["rows"]]
    f = lambda L, k: (sum(r[k] for r in L) / len(L)) if L else float("nan")
    print(f"{name:14s} {s('depletions'):8d} {s('stepbacks'):6d} {s('ladder_ok'):6d} {s('history_ok'):6d} {s('rebuilds_uniform'):6d} | "
          f"{len(rec):20d} {f(rec,'exact'):6.1%} {f(rec,'best'):6.0%} {f(rec,'mean'):5.0%} | {f(later,'mean'):10.0%} | "
          f"{st.mean(allm):14.1%} | {1000*st.mean(x['upd_mean'] for x in R):6.0f} {max(x['upd_max'] for x in R):5.2f} "
          f"{s('upd_over1'):4d} {s('upd_over15'):5d} | {sum(r['n'] < 8 for r in allrows)/len(allrows):6.1%} "
          f"{sum(r['n'] < 2 for r in allrows)/len(allrows):6.1%} {sum(x.get('topups', 0) for x in R):6d}")
    by = collections.defaultdict(list)
    for r in rows:
        by[r["kind"]].append(r)
    for k in ("normal", "stepped_back", "ladder", "history_rebuilt", "rebuilt"):
        L = by.get(k)
        if L:
            print(f"    {k:16s} {len(L):5d} moves: true board held {f(L,'exact'):5.1%} | best board {f(L,'best'):.0%} | typical {f(L,'mean'):.0%}")
    lad = [d for x in R for d in x["ladder_depths"]]
    if lad:
        print("    ladder depths used: " + ", ".join(f"{d}: {c}" for d, c in sorted(collections.Counter(lad).items())))

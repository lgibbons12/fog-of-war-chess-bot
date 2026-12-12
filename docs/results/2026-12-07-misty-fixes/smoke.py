import sys, collections
from multiprocessing import Pool
sys.path.insert(0, "/home/user/fog-of-war-chess-bot")
from bot.agents.hybrid_misty_agent import HybridMistyAgent as H
from harness.game import play_game
C = collections.Counter()
of = H._filter_roots
def filt(self, view, moves, roots):
    out = of(self, view, moves, roots)
    assert out and set(out) <= set(roots), "filter broke roots"
    for k in ("heavy_dropped", "risk_dropped", "calm_dropped"):
        if self.stats[k]: C[k] += 1
    C["dec"] += 1
    return out
H._filter_roots = filt
def task(t):
    a, s, white = t
    C.clear()
    g = play_game(a if white else "misty", "misty" if white else a, s, s + 1, strict=True)
    side = "white" if white else "black"
    th = g["thinkSeconds"][side]
    return a, white, g["result"], g["reason"], g["plies"], round(max(th), 2), round(sum(th)/len(th), 2), round(sum(th),1), dict(C)
if __name__ == "__main__":
    ts = [(a, s, w) for a in sys.argv[1:] for s, w in ((11, True), (12, False))]
    with Pool(4) as p:
        for r in p.imap_unordered(task, ts): print(*r, flush=True)

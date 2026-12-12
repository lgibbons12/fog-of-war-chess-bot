"""Invariant checks for the hybrid variants during real games (Dec 7 pre-flight)."""
import sys, json
from multiprocessing import Pool
sys.path.insert(0, "/home/user/fog-of-war-chess-bot")
import chess
from bot.agents.hybrid_misty_agent import HybridMistyAgent as H
from bot.safety import apply_move, king_safety
from harness.game import play_game

C = {"decisions": 0, "guard_applied": 0, "guard_viol": 0, "guard_passthrough_ok": 0,
     "pre_applied": 0, "pre_viol": 0, "rerank_calls": 0, "rerank_changed": 0, "rerank_viol": 0,
     "exposed_before": 0, "dropped_misty_choice": 0}
orig_filter, orig_final = H._filter_roots, H._final_move

def filt(self, view, moves, roots):
    C["decisions"] += 1
    out = orig_filter(self, view, moves, roots)
    assert out and set(out) <= set(roots)
    exp = {m: bool(king_safety(apply_move(view, m, self.side), self.side, self.possibility).exposed) for m in roots}
    clean = [m for m in roots if not exp[m]]
    if clean:
        if self.stats["guard_applied"]: C["guard_applied"] += 1
        if any(exp[m] for m in out): C["guard_viol"] += 1
        if exp[roots[0]]: C["dropped_misty_choice"] += 1
    else:
        guarded = roots
        if not self.prefilter and out != roots: C["guard_viol"] += 1
        else: C["guard_passthrough_ok"] += 1
    if any(exp.values()): C["exposed_before"] += 1
    if self.prefilter:
        guarded = clean or roots
        if len(guarded) > self.keep:
            C["pre_applied"] += 1
            tact = [m for m in guarded if self._tactical(view, m)]
            if not set(tact) <= set(out) or len(out) > len(tact) + self.keep: C["pre_viol"] += 1
            if [m for m in guarded if m in set(out)] != out: C["pre_viol"] += 1  # order kept
    return out

def final(self, result, roots):
    mv = orig_final(self, result, roots)
    if self.rerank and result.root_scores and len(roots) > 1:
        C["rerank_calls"] += 1
        order = sorted(range(len(roots)), key=lambda i: (-result.root_scores[i], -result.root_means[i], i))
        allowed = {roots[i] for i in order[: self.top_k]} | {result.move}
        if mv not in allowed: C["rerank_viol"] += 1
        if mv != result.move: C["rerank_changed"] += 1
    return mv

H._filter_roots, H._final_move = filt, final

def task(t):
    a, b, s, white = t
    for k in C: C[k] = 0
    g = play_game(a if white else b, b if white else a, s, s + 1, strict=True)
    side = "white" if white else "black"
    think = g["thinkSeconds"][side]
    return a, b, g["result"], g["reason"], g["plies"], max(think), sum(think) / len(think), dict(C)

if __name__ == "__main__":
    tasks = [(a, b, s, w) for a in ("hybrid_guard", "hybrid_prefilter", "hybrid_rerank")
             for b in ("hunter", "misty") for s, w in ((11, True), (12, False))]
    tot = {}
    with Pool(4) as p:
        for a, b, res, why, plies, mx, mean, c in p.imap(task, tasks):
            print(f"{a:17s} vs {b:7s} {res:8s} {why:22s} plies={plies:4d} think mean={mean:.2f}s max={mx:.2f}s {json.dumps(c)}", flush=True)
            t = tot.setdefault(a, {k: 0 for k in c})
            for k, v in c.items(): t[k] += v
    print("TOTALS"); [print(a, json.dumps(t)) for a, t in tot.items()]

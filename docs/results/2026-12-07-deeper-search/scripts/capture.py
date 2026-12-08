"""Record Misty search inputs from real harness games (for a deterministic benchmark)."""
import pickle, sys, random
import bot.agents.misty_agent as ma
from harness.game import play_game
CAP = []
orig = ma.search
def rec(boards, roots, side, rng, **kw):
    CAP.append(dict(boards=[b.copy() for b in boards], roots=list(roots), side=side,
                    rng_state=rng.getstate(), profile=kw.get("opponent_profile") is not None))
    return orig(boards, roots, side, rng, **kw)
ma.search = rec
out = sys.argv[1]
for s in range(int(sys.argv[2])):
    g = play_game("hybrid_rerank_refill", "particle_ev100_prior10", 100+s, 200+s, record_frames=False, strict=False)
    print(s, g["result"], g["reason"], g["plies"], len(CAP), flush=True)
    g = play_game("particle_ev100_prior10", "hybrid_rerank_refill", 300+s, 400+s, record_frames=False, strict=False)
    print(s, g["result"], g["reason"], g["plies"], len(CAP), flush=True)
pickle.dump(CAP, open(out, "wb"))

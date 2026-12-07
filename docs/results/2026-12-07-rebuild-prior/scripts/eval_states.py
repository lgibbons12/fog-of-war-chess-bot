"""A/B the full rebuild on identical states from held-out public arena games.

usage: eval_states.py TABLE.json N_GAMES EVERY OUT.jsonl
For each held-out game and each side: follow the game with a possibility tracker (safety_v2 agent, observe+record only);
at every EVERY-th own decision ply from ply 10, rebuild 64 boards with each method (same rng seed) and score against truth.
"""
import sys, json, time, random
from multiprocessing import Pool
sys.path.insert(0, "/home/user/fog-of-war-chess-bot"); sys.path.insert(0, "/tmp/rp/scripts")
import chess
from bot.agents import REGISTRY
from bot.particles import ParticleTracker, MODELS
from referee import observation
from harness.arena_data import load_replays, split_by_time, iter_positions
import prior_draw

import os
METHODS = [("uniform", None)] + [(f"learned_e{e}", float(e)) for e in os.environ.get("EPS", "0.0 0.05 0.1 0.3").split()]
PRIOR = {}

def score(ps, board, obs, side):
    hid = [(sq, pc) for sq, pc in board.piece_map().items() if pc.color != side and obs[sq] == "?"]
    fen = board.board_fen()
    r = dict(n=len(ps), exact=any(p.board.board_fen() == fen for p in ps), hidden=len(hid))
    if hid and ps:
        sc = [sum(p.board.piece_at(sq) == pc for sq, pc in hid) / len(hid) for p in ps]
        r.update(best=max(sc), mean=sum(sc) / len(sc))
    return r

def run(args):
    moves, gid, table, every = args
    if table not in PRIOR: PRIOR[table] = {e: prior_draw.Prior(table, eps=e) for _, e in METHODS if e is not None}
    rows = []
    for side in (chess.WHITE, chess.BLACK):
        agent = REGISTRY["tracked_v2"](side, 180, 2, 3, strict=False)
        from referee import FowBoard
        board = FowBoard(); k = 0
        for ply, uci in enumerate(moves):
            obs = observation(board, side); agent.observe(obs)
            mv = chess.Move.from_uci(uci)
            if (ply % 2 == 0) == side:
                if ply >= 10:
                    k += 1
                    if k % every == 0:
                        for name, e in METHODS:
                            t = ParticleTracker(side, 64, MODELS["uniform"](), random.Random(ply * 7 + side), strict=False)
                            if e is not None:
                                t.prior = PRIOR[table][e]; t._prior_bucket = t.prior.bucket(ply)
                                t._draw = prior_draw.weighted_draw.__get__(t)
                            t._particles = []; st = time.perf_counter()
                            t._regenerate(obs, ply, agent.possibility, agent.tracker.rights)
                            dt = time.perf_counter() - st
                            r = score(t.particles(), board, obs, side)
                            r.update(game=gid, ply=ply, side=int(side), method=name, sec=dt)
                            rows.append(r)
                agent.record(mv)
            board.push(mv)
    return rows

if __name__ == "__main__":
    table, n, every, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
    games, _ = load_replays("/tmp/arena/data/arena")
    fit, held = split_by_time(games)
    held = sorted(held, key=lambda g: g.id)[:n]
    with Pool(4) as p, open(out, "w") as fo:
        for rows in p.imap_unordered(run, [(g.moves, g.id, table, every) for g in held]):
            for r in rows: fo.write(json.dumps(r) + "\n")
            fo.flush()

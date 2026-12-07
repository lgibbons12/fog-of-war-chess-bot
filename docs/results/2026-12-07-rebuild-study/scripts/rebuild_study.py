"""Replay study: how well β 10's particle boards recover after a collapse, per recovery scheme.

usage: rebuild_study.py VARIANT N_GAMES OUT.jsonl [WORKERS]
VARIANT: base | ladder | history | both   (see VARIANTS)
Arena NeuMan games (first N, sorted by file name); observe + record only. Truth used only for scoring.
"""
import sys, json, glob, random
from multiprocessing import Pool
sys.path.insert(0, "/home/user/fog-of-war-chess-bot")
from bot.agents import REGISTRY
from bot.particles import MODELS
from bot.recovery_particles import RecoveryTracker
from referee import observation
from harness.arena_data import parse_replay, iter_positions, NEUMAN_ID

VARIANTS = {
    "base": dict(),
    "ladder": dict(ladder=True),
    "history": dict(history=True),
    "both": dict(ladder=True, ladder_fill=True, history=True),
    "ladder_fill": dict(ladder=True, ladder_fill=True),
    "history_p05": dict(history=True, move_p=0.05),
    "history_p30": dict(history=True, move_p=0.30),
    "history_p02": dict(history=True, move_p=0.02),
    "history_p10": dict(history=True, move_p=0.10),
    "history_back": dict(history=True, history_depths=(4, 0), history_draws=256),
    "hist_learned": dict(history=True, move_p=0.02, learned=True),
    "topup": dict(history=True, move_p=0.02, topup=True),
    "topup_learned": dict(history=True, move_p=0.02, learned=True, topup=True),
    "topup_learned_s05": dict(history=True, move_p=0.02, learned=True, topup=True, topup_share=0.05),
    "topup_learned_s50": dict(history=True, move_p=0.02, learned=True, topup=True, topup_share=0.5),
    "topup_learned_b16": dict(history=True, move_p=0.02, learned=True, topup=True, topup_below=16),
    "forced_only": dict(history=True, history_weights=False),
    "weights_only": dict(history=True, history_forced=False),
}


def run(args):
    path, variant = args
    game = parse_replay(json.load(open(path))); side = game.white_id == NEUMAN_ID
    agent = REGISTRY["particle_ev100_prior10"](side, 180, 2, 3, strict=False)
    agent.particles = RecoveryTracker(side, 64, MODELS["uniform"](), random.Random(11), strict=False,
                                      budget=1.0, **VARIANTS[variant])
    t = agent.particles; rows = []; upd = []
    last = dict(reg=0, reexp=0, lad=0, hist=0); since_rebuild = None
    for ply, (board, move, _) in enumerate(iter_positions(game)):
        obs = observation(board, side); agent.observe(obs)
        if agent.particles is None: break
        upd.append(t.last_update_seconds)
        if (ply % 2 == 0) == side:
            cur = dict(reg=t.regenerations, reexp=t.reexpansions, lad=t.ladder_ok, hist=t.history_ok)
            if cur["hist"] > last["hist"]: kind = "history_rebuilt"
            elif cur["reg"] > last["reg"]: kind = "rebuilt"
            elif cur["lad"] > last["lad"]: kind = "ladder"
            elif cur["reexp"] > last["reexp"]: kind = "stepped_back"
            else: kind = "normal"
            if cur["reg"] > last["reg"]: since_rebuild = 0
            elif since_rebuild is not None: since_rebuild += 1
            last = cur
            ps = t.particles()
            if ps:
                hid = [(sq, pc) for sq, pc in board.piece_map().items() if pc.color != side and obs[sq] == "?"]
                fen = board.board_fen()
                row = dict(ply=ply, kind=kind, since_rebuild=since_rebuild, n=len(ps),
                           exact=any(p.board.board_fen() == fen for p in ps), hidden=len(hid))
                if hid:
                    scores = [sum(p.board.piece_at(sq) == pc for sq, pc in hid) / len(hid) for p in ps]
                    row.update(best=max(scores), mean=sum(p.weight * s for p, s in zip(ps, scores)))
                rows.append(row)
            agent.record(move)
    return dict(game=game.id, variant=variant, rows=rows, depletions=t.depletions,
                rebuilds_uniform=t.regenerations - t.history_ok, history_ok=t.history_ok,
                history_depths=t.history_used_depths, stepbacks=t.reexpansions - t.ladder_ok,
                ladder_ok=t.ladder_ok, ladder_depths=t.ladder_depths, recovery_s=t.recovery_seconds,
                upd_mean=sum(upd) / max(len(upd), 1), upd_max=max(upd, default=0),
                upd_over1=sum(u > 1.0 for u in upd), upd_over15=sum(u > 1.5 for u in upd),
                topups=getattr(t, 'topups', 0), topup_s=getattr(t, 'topup_seconds', []))


if __name__ == "__main__":
    variant, n, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    workers = int(sys.argv[4]) if len(sys.argv) > 4 else 2
    files = sorted(glob.glob("/tmp/arena/data/arena-neuman/*.json"))[:n]
    with Pool(workers) as p, open(out, "w") as fo:
        for r in p.imap(run, [(f, variant) for f in files]):
            fo.write(json.dumps(r) + "\n"); fo.flush()

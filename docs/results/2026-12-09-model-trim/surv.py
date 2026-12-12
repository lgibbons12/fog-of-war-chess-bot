"""True-board survival at each 1M-cap event, for every trim split at once (ADR 0065).
Tracker only (no Stockfish). Follows the 80/20 path (msf_om2t). At each cap event, before trimming:
is the true board in P, and its rank among the model's top 1M. Expected survival per split s:
rank < s*cap -> 1; else (cap - s*cap)/(size - s*cap). Uniform (v14): cap/size.
Usage: surv.py games.jsonl out.jsonl shard nshards"""
import sys, json, time
sys.path.insert(0, '/home/user/fog-of-war-chess-bot')
import chess
from referee import FowBoard, observation
from bot.agents import REGISTRY
from bot.agents.misty_sf_agent import MistySfAgent

path, out, shard, n = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
rows = [json.loads(l) for l in open(path)][shard::n]
f = open(out, 'a')

for g in rows:
    side = chess.WHITE if g['side'] == 'w' else chess.BLACK
    b = FowBoard(); ag = REGISTRY['msf_om2t'](side, 180.0, 2.0, 0); ag.diag = False
    orig = ag._model_trim
    state = {}
    def meas():
        cap = ag._trim_cap; size = ag.enum.size
        if size > cap:
            t0 = time.perf_counter()
            from bot.opp_model import move_table
            ps = ag.enum._pstate
            table = move_table(ag._om_w, ag.tracker.current, ag._om_mem, ag.side, ag.ply)
            idx, _, _ = ps.score_top_k(table, cap, 0.0)
            fens = ps.get_by_index(list(idx))
            tf = state['tf']; rank = None
            for r, fe in enumerate(fens):
                if fe.split(' ')[0] == tf: rank = r; break
            inP = True if rank is not None else any(fe.split(' ')[0] == tf for fe in ps.all_positions())
            rec = dict(id=g['id'], side=g['side'], ply=state['ply'], size=size, inP=inP, rank=rank,
                       meas_s=round(time.perf_counter() - t0, 2))
            if inP:
                for s in (0.0, 0.6, 0.8, 1.0):
                    k = int(cap * s)
                    rec[f's{int(s*100)}'] = 1.0 if (rank is not None and rank < k) else (cap - k) / (size - k)
            f.write(json.dumps(rec) + '\n'); f.flush()
        orig()
    ag._model_trim = meas
    try:
        for i, u in enumerate(g['moves'].split()):
            state['tf'] = b.board_fen(); state['ply'] = i
            ag.observe(observation(b, side))
            m = chess.Move.from_uci(u)
            if b.turn == side:
                ag.record(m)
            b.push(m)
            state['tf'] = b.board_fen()
        f.write(json.dumps(dict(id=g['id'], side=g['side'], done=True, plies=i + 1)) + '\n'); f.flush()
    except Exception as e:
        f.write(json.dumps(dict(id=g['id'], side=g['side'], error=repr(e))) + '\n'); f.flush()

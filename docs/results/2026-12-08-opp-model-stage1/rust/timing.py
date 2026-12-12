import sys, json, time, random, chess
sys.path.insert(0, '/tmp/rs/repo_new')
from referee import FowBoard, observation
from bot.agents import REGISTRY
from bot.agents.misty_sf_agent import MistySfAgent
from bot import opp_model as om
MistySfAgent._start_engine = lambda self: None
w = json.load(open('/tmp/om/lin_425/opp_model.json'))['w']
for t in range(om.OFF_THREAT, om.OFF_DEV): w[t] = 0.0
done = 0
for line in open('/tmp/om/list2.jsonl').readlines()[:12]:
    it = json.loads(line); g = json.load(open(it['path']))
    side = chess.WHITE if it['side'] == 'w' else chess.BLACK
    ag = REGISTRY['msf_cd_bc'](side, 180.0, 2.0, 0); ag.diag = False
    b = FowBoard(); mem = om.SquareMemory()
    for i, f in enumerate(g['frames'][1:81]):
        v = observation(b, side); ag.observe(v); mem.update(v, i); m = chess.Move.from_uci(f['move'])
        if b.turn == side:
            n = ag.enum.size
            if n > 150000 and done < 6:
                t0 = time.perf_counter(); table = om.move_table(w, v, mem, side, i); t1 = time.perf_counter()
                idx, sc, scanned = ag.enum._pstate.score_top_k(table, 1000)
                t2 = time.perf_counter()
                fens = ag.enum._pstate.get_by_index(idx[:5])
                chk = []
                for fen, s in zip(fens, sc[:5]):
                    bb = chess.Board(fen)
                    chk.append(round(s - sum(table[sq*13 + (0 if bb.piece_at(sq) is None else bb.piece_type_at(sq) + (0 if bb.color_at(sq) else 6))] for sq in range(64)), 4))
                idx2, sc2, sc_n = ag.enum._pstate.score_top_k(table, 1000, 0.05)
                print(f"|P|={n} table {1000*(t1-t0):.1f} ms, full scan {1000*(t2-t1):.1f} ms, check {chk}, 50ms-boxed scanned {sc_n}", flush=True)
                done += 1
            ag.record(m)
        b.push(m)

"""Linear opponent model on v13's own arena games: at every one of our moves, is the true board in P,
and in the model's top 32/64/96/1000 (vs uniform k/|P|)? Weights: trial (v13) and interim.
Usage: lin13.py games.txt OUT shard n"""
import sys, json, chess, random
sys.path.insert(0, '/home/user/fog-of-war-chess-bot')
from referee import FowBoard, observation
from bot.agents import REGISTRY
from bot import opp_model
W = {'trial': opp_model.OppModel.load('/home/user/fog-of-war-chess-bot/docs/results/2026-12-08-opp-model-trial1182/opp_model.json').w,
     'interim': opp_model.OppModel.load('/tmp/bs/interim_opp_model.json').w}
rows = [l.rstrip('\n').split('|') for l in open(sys.argv[1])][int(sys.argv[3])::int(sys.argv[4])]
out = open(sys.argv[2], 'a')
for p in rows:
    gid, col, res, moves = p[0], p[3], p[4], p[5].split()
    side = chess.WHITE if col == 'w' else chess.BLACK
    won = (res.startswith('1-0') and col == 'w') or (res.startswith('0-1') and col == 'b')
    b = FowBoard(); ag = REGISTRY['msf_om2'](side, 180.0, 2.0, 0); ag.diag = False
    try:
        for i, u in enumerate(moves):
            ag.observe(observation(b, side))
            m = chess.Move.from_uci(u)
            if b.turn == side:
                size = ag.enum.size
                tf = b.board_fen()
                r = dict(id=gid, ply=i, P=size, won=won, opp=p[2])
                if size > 0:
                    for name, w in W.items():
                        table = opp_model.move_table(w, ag.tracker.current, ag._om_mem, side, ag.ply)
                        k = min(1000, size)
                        idx, _, scanned = ag.enum._pstate.score_top_k(table, k, 5.0)
                        fens = [f.split(' ')[0] for f in ag.enum._pstate.get_by_index(list(idx))]
                        rank = fens.index(tf) if tf in fens else None
                        r[name] = rank
                    # true board in P at all? (only checkable cheaply when P small)
                    if size <= 200000:
                        allf = set(f.split(' ')[0] for f in ag.enum._pstate.get_by_index(list(range(size))))
                        r['inP'] = tf in allf
                out.write(json.dumps(r) + '\n'); out.flush()
                ag.record(m)
            b.push(m)
    except Exception as e:
        out.write(json.dumps(dict(id=gid, error=repr(e))) + '\n'); out.flush()

"""Quiz msf_cd_bc vs msf_om1 on one belief replay per game (1M cap, memory tracked from ply 0).
Usage: omquiz.py items.jsonl OUT shard nshards"""
import sys, json, chess, time
sys.path.insert(0, '/home/user/fog-of-war-chess-bot')
from referee import FowBoard, observation
from bot.agents import REGISTRY
V = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 100}
def king_bad(b, m, side):
    a = b.copy(stack=False); a.push(m); k = a.king(side)
    return k is None or a.is_attacked_by(not side, k)
def heavy_hang(a, side):
    for sq in a.pieces(chess.QUEEN, side) | a.pieces(chess.ROOK, side):
        att = a.attackers(not side, sq)
        if att and (min(V[a.piece_type_at(q)] for q in att) < V[a.piece_type_at(sq)] or not a.attackers(side, sq)):
            return True
    return False
path, out, shard, n = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
items = [json.loads(l) for l in open(path)]
games = {}
for it in items:
    games.setdefault((it['id'], it['side']), []).append(it)
keys = sorted(games)[shard::n]
with open(out, 'a') as f:
    for key in keys:
        its = sorted(games[key], key=lambda x: x['ply'])
        side = chess.WHITE if key[1] == 'w' else chess.BLACK
        moves = its[-1]['moves'].split()
        plies = {it['ply']: it for it in its}
        b = FowBoard(); ag = REGISTRY['msf_om1'](side, 180.0, 2.0, 0); ag.diag = False
        w = ag._om_w
        try:
            for i, u in enumerate(moves):
                ag.observe(observation(b, side))
                m = chess.Move.from_uci(u)
                if b.turn == side:
                    if i in plies:
                        it = plies[i]
                        for name, ww in (('msf_cd_bc', None), ('msf_om1', w)):
                            ag._om_w = ww
                            t = time.perf_counter(); ch = ag._select(120.0); dt = time.perf_counter() - t
                            kb = king_bad(b, ch, side)
                            a = b.copy(stack=False); a.push(ch)
                            ok = (not kb) if it['kind'] == 'K' else (not kb and not heavy_hang(a, side))
                            f.write(json.dumps(dict(agent=name, id=it['id'], ply=i, kind=it['kind'], src=it['src'],
                                                    elo_opp=it['elo_opp'], bad=it['bad'], choice=ch.uci(), ok=ok,
                                                    t=round(dt, 2), P=ag.enum.size, om=ag.stats.get('om'))) + '\n')
                            f.flush()
                        ag._om_w = w
                    ag.record(m)
                    if ag.book is not None:
                        ag.book.played_move(m)
                b.push(m)
        except Exception as e:
            f.write(json.dumps(dict(id=key[0], error=repr(e))) + '\n'); f.flush()

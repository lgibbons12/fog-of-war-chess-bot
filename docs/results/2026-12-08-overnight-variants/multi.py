"""Like run.py, but one belief replay per game serves several msf_* configs: at each item ply the
same agent object is switched to each registry config's keyword settings (except the belief cap)
and asked for a move. Usage: multi.py items.jsonl OUT shard nshards NAME [NAME ...]"""
import sys, json, chess, time
sys.path.insert(0, '/home/user/fog-of-war-chess-bot')
from referee import FowBoard, observation
from bot.agents import REGISTRY
from bot.agents.misty_sf_agent import MistySfAgent
V = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 100}


def king_bad(b, m, side):
    a = b.copy(stack=False); a.push(m); k = a.king(side)
    return k is None or a.is_attacked_by(not side, k)


def heavy_hang(a, side):
    for sq in a.pieces(chess.QUEEN, side) | a.pieces(chess.ROOK, side):
        att = a.attackers(not side, sq)
        if not att:
            continue
        if min(V[a.piece_type_at(q)] for q in att) < V[a.piece_type_at(sq)] or not a.attackers(side, sq):
            return True
    return False


DEFAULTS = dict(sf_boards=32, sf_nodes=400, max_nodes=2000, w_mean=0.7, spend=1.0, king_first=False,
                heavy_w_mean=None, tiebreak=False, worst_frac=None, convert=False, repair_target=0,
                wide_veto=False, deepen=False, fog_check=0.0, hedge=0, prior_beta=0.0, tm=False,
                book_king_boards=0, fog_top=8, fog_boards=24, veto_boards=0, tilt=0.0)
path, out, shard, n = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
names = sys.argv[5:]
cfgs = {}
for name in names:
    kw = dict(DEFAULTS)
    reg = REGISTRY[name.split('@')[0]]
    kw.update({k: v for k, v in reg.keywords.items() if k != 'p_max_size'} if hasattr(reg, 'keywords') else {})
    cfgs[name] = kw
items = [json.loads(l) for l in open(path)]
games = {}
for it in items:
    games.setdefault((it['id'], it['side']), []).append(it)
keys = sorted(games)[shard::n]
place = MistySfAgent._load_placement()
with open(out, 'a') as f:
    for key in keys:
        its = sorted(games[key], key=lambda x: x['ply'])
        side = chess.WHITE if key[1] == 'w' else chess.BLACK
        moves = its[-1]['moves'].split()
        plies = {it['ply']: it for it in its}
        b = FowBoard(); ag = REGISTRY['msf_cd'](side, 180.0, 2.0, 0); ag.diag = False
        ag._place = place
        try:
            for i, u in enumerate(moves):
                ag.observe(observation(b, side))
                m = chess.Move.from_uci(u)
                if b.turn == side:
                    if i in plies:
                        it = plies[i]
                        for name, kw in cfgs.items():
                            for k, v in kw.items():
                                setattr(ag, k, v)
                            t = time.perf_counter(); ch = ag._select(120.0); dt = time.perf_counter() - t
                            kb = king_bad(b, ch, side)
                            a = b.copy(stack=False); a.push(ch)
                            ok = (not kb) if it['kind'] == 'K' else (not kb and not heavy_hang(a, side))
                            f.write(json.dumps(dict(agent=name, id=it['id'], ply=i, kind=it['kind'], src=it['src'],
                                                    elo_opp=it['elo_opp'], bad=it['bad'], choice=ch.uci(), ok=ok,
                                                    same=ch.uci() == it['bad'], t=round(dt, 2), P=ag.enum.size)) + '\n')
                            f.flush()
                    ag.record(m)
                    if getattr(ag, 'book', None) is not None:
                        ag.book.played_move(m)
                b.push(m)
        except Exception as e:
            f.write(json.dumps(dict(id=key[0], error=repr(e))) + '\n'); f.flush()

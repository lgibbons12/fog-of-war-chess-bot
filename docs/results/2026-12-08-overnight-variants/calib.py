"""Is Misty's uniform belief calibrated about threats? At every 4th own ply of random games between
1600+ teams, compare the true board's threat score with the belief sample's (256 boards).
Threat = attacks by hidden enemy pieces on our king's zone (king + neighbours) + 0.5 x our attacked pieces.
Prints the rank of the true value within the sample (0..1, ties split); calibrated -> mean 0.5."""
import sys, json, chess, os, random
sys.path.insert(0, '/home/user/fog-of-war-chess-bot')
from referee import FowBoard, observation
from bot.agents import REGISTRY
ELO = json.load(open('/home/user/work/quiz/elo.json'))
def threat(b, side, view):
    enemy = not side; k = b.king(side)
    if k is None: return 0.0
    zone = chess.SquareSet(chess.BB_KING_ATTACKS[k]) | chess.SquareSet.from_square(k)
    t = 0.0
    for sq in chess.SquareSet(b.occupied_co[enemy]):
        if view[sq] != '?': continue
        att = b.attacks(sq)
        t += len(att & zone)
        t += 0.5 * len(att & chess.SquareSet(b.occupied_co[side]))
    return t
shard, n = int(sys.argv[1]), int(sys.argv[2])
data = '/home/user/work/replays/data/arena'
names = sorted(os.listdir(data)); rng = random.Random(1); rng.shuffle(names)
picked = []
for nm in names:
    g = json.load(open(os.path.join(data, nm)))
    if 'white' not in g or 'frames' not in g or 'NeuMan' in (g['white'], g['black']): continue
    if min(ELO.get(g['white'], 0), ELO.get(g['black'], 0)) >= 1600 and len(g['frames']) > 30:
        picked.append(g)
    if len(picked) >= 32: break
for g in picked[shard::n]:
    moves = [f['move'] for f in g['frames'][1:]]
    side = rng.choice([chess.WHITE, chess.BLACK])
    b = FowBoard(); ag = REGISTRY['msf_cd'](side, 180., 2., 0); ag.diag = False
    for i, u in enumerate(moves):
        view = observation(b, side); ag.observe(view)
        m = chess.Move.from_uci(u)
        if b.turn == side:
            if i >= 10 and (i // 2) % 4 == 0 and ag.enum.size > 1:
                samp = ag._boards(256)
                tv = threat(b, side, view); sv = [threat(x, side, view) for x in samp]
                rank = (sum(v < tv for v in sv) + 0.5 * sum(v == tv for v in sv)) / len(sv)
                print(json.dumps(dict(id=g['id'], ply=i, P=ag.enum.size, true=tv, mean=round(sum(sv)/len(sv), 2), rank=round(rank, 3),
                                      lost=(g['result'] == ('0-1' if side else '1-0')))), flush=True)
            ag.record(m)
            if ag.book is not None: ag.book.played_move(m)
        b.push(m)

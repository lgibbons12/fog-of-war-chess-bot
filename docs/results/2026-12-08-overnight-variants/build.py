"""Build a strong-opponent replay quiz from arena replays (data dir) + our recent games.
Items:
  K: the mover's final move left its king capturable and lost, while a safe move existed.
  H: the mover moved, and next ply the opponent captured a queen/rook of the mover with a piece
     the mover could not see, for a material loss (capturer cheaper or the square undefended),
     while some legal move left no queen/rook of the mover en prise that way.
Writes items.jsonl: {id, side, ply, kind, moves (up to and incl. the bad move), elo_mover, elo_opp, bad}.
"""
import sys, json, os, random, chess
sys.path.insert(0, '/home/user/fog-of-war-chess-bot')
from referee import FowBoard, observation
ELO = json.loads(open(sys.argv[2]).read())
V = {1:1,2:3,3:3,4:5,5:9,6:100}

def king_bad(b, m, side):
    a = b.copy(stack=False); a.push(m); k = a.king(side)
    return k is None or a.is_attacked_by(not side, k)

def heavy_hang(a, side):
    """After the mover's move (board a, opponent to move): some Q/R of side capturable for a loss."""
    for sq in a.pieces(chess.QUEEN, side) | a.pieces(chess.ROOK, side):
        att = a.attackers(not side, sq)
        if not att: continue
        cheapest = min(V[a.piece_type_at(q)] for q in att)
        if cheapest < V[a.piece_type_at(sq)] or not a.attackers(side, sq):
            return True
    return False

def items_from(g, want_side=None):
    moves = [f['move'] for f in g['frames'][1:]]
    if g.get('reason') != 'King capturable' or g['result'] not in ('1-0', '0-1'): return []
    loser = chess.BLACK if g['result'] == '1-0' else chess.WHITE
    if want_side is not None and loser != want_side: return []
    out = []
    b = FowBoard()
    for i, u in enumerate(moves):
        m = chess.Move.from_uci(u)
        if b.turn == loser:
            legal = list(b.generate_pseudo_legal_moves())
            if i >= len(moves) - 2 and king_bad(b, m, loser):
                if any(not king_bad(b, x, loser) for x in legal):
                    out.append(dict(kind='K', ply=i, bad=u))
            elif i + 1 < len(moves):
                a = b.copy(stack=False); a.push(m)
                r = chess.Move.from_uci(moves[i+1])
                cap = a.piece_at(r.to_square)
                view = observation(b, loser)
                if (cap is not None and cap.color == loser and cap.piece_type in (chess.QUEEN, chess.ROOK)
                        and view[r.from_square] == '?' and heavy_hang(a, loser)):
                    ok = False
                    for x in legal:
                        c = b.copy(stack=False); c.push(x)
                        if not king_bad(b, x, loser) and not heavy_hang(c, loser):
                            ok = True; break
                    if ok:
                        out.append(dict(kind='H', ply=i, bad=u))
        b.push(m)
    for it in out:
        it.update(id=g['id'], side='w' if loser else 'b', moves=' '.join(moves[:it['ply']+1]))
    return out

if __name__ == '__main__':
    data = sys.argv[1]; rng = random.Random(0)
    strong, ours = [], []
    for name in sorted(os.listdir(os.path.join(data, 'arena'))):
        g = json.load(open(os.path.join(data, 'arena', name)))
        if 'white' not in g or 'frames' not in g: continue
        w, bl = ELO.get(g['white'], 0), ELO.get(g['black'], 0)
        if 'NeuMan' in (g['white'], g['black']):
            continue
        if min(w, bl) >= 1600:
            for it in items_from(g):
                it['elo_mover'] = w if it['side']=='w' else bl; it['elo_opp'] = bl if it['side']=='w' else w
                it['src'] = 'strong'; strong.append(it)
    for name in sorted(os.listdir(os.path.join(data, 'arena-neuman'))):
        g = json.load(open(os.path.join(data, 'arena-neuman', name)))
        if 'white' not in g or 'frames' not in g: continue
        if 'NeuMan' not in (g['white'], g['black']): continue
        us = chess.WHITE if g['white']=='NeuMan' else chess.BLACK
        opp = g['black'] if us else g['white']
        if ELO.get(opp, 0) < 1500: continue
        for it in items_from(g, us):
            it['elo_mover'] = 0; it['elo_opp'] = ELO[opp]; it['src'] = 'ours'; ours.append(it)
    rng.shuffle(strong); rng.shuffle(ours)
    K = [x for x in strong if x['kind']=='K'][:40]; H = [x for x in strong if x['kind']=='H'][:30]
    oK = [x for x in ours if x['kind']=='K'][:20]; oH = [x for x in ours if x['kind']=='H'][:10]
    print('available strong K/H', sum(x['kind']=='K' for x in strong), sum(x['kind']=='H' for x in strong),
          'ours K/H', sum(x['kind']=='K' for x in ours), sum(x['kind']=='H' for x in ours))
    with open('items.jsonl', 'w') as f:
        for it in K + H + oK + oH:
            f.write(json.dumps(it) + '\n')

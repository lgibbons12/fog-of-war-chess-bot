"""Per-game and per-loss analysis of NeuMan v3 arena games (compact format from data/*.txt)."""
import sys, json, glob, os
import chess
sys.path.insert(0, os.environ.get('REPO', '/home/user/fog-of-war-chess-bot'))
from referee import FowBoard, fow_moves, observation

VAL = {1:1, 2:3, 3:3, 4:5, 5:9, 6:0}
RAT = json.load(open(os.path.join(os.path.dirname(__file__), '..', 'data', 'ratings.json')))

def mat(b, c):
    return sum(VAL[p.piece_type] for p in b.piece_map().values() if p.color == c)

def king_attacked(b, color):
    k = b.king(color)
    return k is not None and bool(b.attackers(not color, k))

def load():
    rows = []
    for f in sorted(glob.glob(os.path.join(os.path.dirname(__file__), '..', 'data', 'v3-games-part*.txt'))):
        for line in open(f):
            line = line.strip()
            if not line: continue
            gid, when, col, opp, oppv, res, why, moves, thinks = line.split('|')
            rows.append(dict(id=gid, when=when, me=(col == 'W'), opp=opp, oppv=int(oppv), result=res,
                             reason={'K': 'king capturable', 'T': 'threefold'}[why],
                             moves=moves.split(), thinks=[int(x)/10 for x in thinks.split('.')]))
    return rows

def analyse(g):
    me = g['me']
    b = FowBoard()
    boards = [b.copy(stack=False)]
    obs_before = []      # our observation before each of our moves (index = ply-1 of our move)
    lost_free = []       # (ply, value, capturer_hidden, moved_there_last_move)
    hidden_checks = 0; escaped = 0; visible_checks = 0; vis_escaped = 0
    my_thinks = []
    last_my_dest = None
    shuffles = 0
    my_moves = []
    prev_ob = None
    for k, u in enumerate(g['moves'], start=1):
        mv = chess.Move.from_uci(u)
        mover = b.turn
        if mover == me:
            ob = observation(b, me)
            my_thinks.append((k, g['thinks'][k-1]))
            if king_attacked(b, me):
                ks = b.king(me)
                vis = any(ob[s] != '?' for s in b.attackers(not me, ks))
                b2 = b.copy(stack=False); b2.push(mv)
                ok = not king_attacked(b2, me)
                if vis:
                    visible_checks += 1; vis_escaped += ok
                else:
                    hidden_checks += 1; escaped += ok
            my_moves.append(u)
            if len(my_moves) >= 3 and my_moves[-1] == my_moves[-3] and my_moves[-1][:2] == my_moves[-2][2:] and my_moves[-1][2:] == my_moves[-2][:2]:
                shuffles += 1
            last_my_dest = (mv.to_square, k)
            prev_ob = ob
        else:
            tgt = b.piece_at(mv.to_square)
            if tgt is not None and tgt.color == me and tgt.piece_type != chess.KING:
                # was the capturer hidden in our last observation before our previous move?
                hidden = (prev_ob[mv.from_square] == '?') if prev_ob is not None else None
                moved_there = last_my_dest is not None and last_my_dest[0] == mv.to_square
                # recapture available? (crude "for free" test: our material net change over this ply and our next ply)
                lost_free.append(dict(ply=k, val=VAL[tgt.piece_type], piece=tgt.symbol(), hidden=hidden, moved_there=moved_there))
        b.push(mv)
        boards.append(b.copy(stack=False))
    plies = len(g['moves'])
    score = 0.5 if g['result'] == '1/2-1/2' else float((g['result'] == '1-0') == me)
    # net free losses: an opponent capture not answered by our capture on the next ply
    caps_by_me = set()
    bb = FowBoard()
    mycap = {}
    for k, u in enumerate(g['moves'], start=1):
        mv = chess.Move.from_uci(u)
        t = bb.piece_at(mv.to_square)
        if bb.turn == me and t is not None:
            mycap[k] = (mv.to_square, VAL[t.piece_type])
        bb.push(mv)
    for c in lost_free:
        rec = mycap.get(c['ply'] + 1)
        c['recaptured'] = rec[1] if rec else 0
        c['net'] = c['val'] - (rec[1] if rec else 0)
    # fallback onset: first of our moves from which every later think < 0.15 s
    fb = None
    for i in range(len(my_thinks)):
        if all(t < 0.15 for _, t in my_thinks[i:]) and len(my_thinks) - i >= 2:
            fb = my_thinks[i][0]; break
    md = lambda p: (mat(boards[min(p, plies)], me) - mat(boards[min(p, plies)], not me))
    r = dict(id=g['id'], when=g['when'], color='W' if me else 'B', opp=g['opp'], oppv=g['oppv'],
             opp_rating=RAT.get(g['opp']), score=score, reason=g['reason'], plies=plies,
             fallback_from_ply=fb, searched_moves=sum(t >= 0.15 for _, t in my_thinks), my_moves=len(my_thinks),
             my_think_mean=round(sum(t for _, t in my_thinks)/max(1, len(my_thinks)), 2),
             opp_think_mean=round(sum(g['thinks'][k-1] for k in range(1, plies+1) if (k % 2 == 1) != me)/max(1, plies - len(my_thinks)), 2),
             md20=md(20), md40=md(40), mdend=md(plies),
             lost_free_60=sum(c['net'] for c in lost_free if c['ply'] <= 60 and c['net'] > 0),
             lost_free_hidden_moved_60=sum(c['net'] for c in lost_free if c['ply'] <= 60 and c['net'] > 0 and c['hidden'] and c['moved_there']),
             lost_free_all=sum(c['net'] for c in lost_free if c['net'] > 0),
             queen_lost_free=any(c['piece'].lower() == 'q' and c['net'] > 0 for c in lost_free),
             hidden_checks=hidden_checks, hidden_escaped=escaped, visible_checks=visible_checks, visible_escaped=vis_escaped,
             shuffles=shuffles)
    if g['reason'] == 'king capturable' and score == 0.0:
        pre, post = boards[-2], boards[-1]
        assert pre.turn == me
        last = chess.Move.from_uci(g['moves'][-1])
        ob = observation(pre, me)
        ks_pre = pre.king(me)
        in_check = bool(pre.attackers(not me, ks_pre))
        ks = post.king(me)
        atk = list(post.attackers(not me, ks))
        moved_king = pre.piece_at(last.from_square).piece_type == chess.KING
        # did the moved piece previously block the attack line?
        safe = []
        for m in fow_moves(pre):
            b2 = pre.copy(stack=False); b2.push(m)
            if not king_attacked(b2, me):
                safe.append(m.uci())
        post_atk = list(post.attackers(not me, ks))
        chk = list(pre.attackers(not me, ks_pre)) if in_check else []
        if in_check:
            chk_vis = any(ob[s] != '?' for s in chk)
            if not chk_vis:
                kind = 'ignored hidden check'
            elif moved_king and last.to_square in chk:
                kind = 'king took the visible checker, but it was guarded by a hidden piece'
            else:
                kind = 'mishandled visible check'
        elif moved_king:
            kind = 'walked king into attack'
        else:
            kind = 'moved a shielding piece (discovered attack)'
        names = lambda b, sq: [chess.piece_name(b.piece_at(x).piece_type) for x in sq]
        r.update(loss_kind=kind, checker=names(pre, chk), killer=names(post, post_atk),
                 killer_visible=any(ob[x] != '?' for x in post_atk if pre.piece_at(x) is not None),
                 safe_moves=len(safe), legal_moves=len(fow_moves(pre)),
                 losing_move=last.uci(), in_fallback_at_end=(fb is not None and fb <= plies),
                 final_think=g['thinks'][-1], final_fen=pre.fen(),
                 check_came_from=g['moves'][-2] if plies >= 2 else None)
    return r

if __name__ == '__main__':
    out = [analyse(g) for g in load()]
    with open(sys.argv[1], 'w') as f:
        for r in out: f.write(json.dumps(r) + '\n')
    print(len(out), 'games')

"""For each enemy capture of our piece: was the capturer visible to us before our previous
move, and in what fraction of belief boards (msf_cd's P, moves forced) was it on its true square?"""
import sys, json, chess
sys.path.insert(0, '/home/user/fog-of-war-chess-bot')
from referee import FowBoard, observation
from bot.agents import REGISTRY
V = {1:1,2:3,3:3,4:5,5:9,6:100}
for line in open(sys.argv[1]):
    g = json.loads(line)
    if g['id'] not in sys.argv[2:]: continue
    side = chess.WHITE if g['us']=='w' else chess.BLACK
    mv = g['moves'].split(); b = FowBoard()
    ag = REGISTRY['msf_cd'](side, 180.0, 2.0, 0); ag.diag=False
    print('==', g['id'])
    prev = None
    for i,u in enumerate(mv):
        obs = observation(b, side); ag.observe(obs)
        m = chess.Move.from_uci(u)
        if b.turn == side:
            prev = (i, u, obs, ag._boards(512), ag.enum.size)
            ag.record(m)
            if ag.book is not None: ag.book.played_move(m)
        else:
            cap = b.piece_at(m.to_square)
            if cap is not None and prev:
                pi, pu, pobs, boards, P = prev
                fr = m.from_square
                piece = b.piece_at(fr)
                vis = pobs[fr] != '?'
                know = sum(1 for x in boards if x.piece_at(fr) == piece)/max(1,len(boards))
                print(f"ply {i} {piece.symbol()}{u} takes our {cap.symbol()} (after our ply {pi} {pu}); capturer visible={vis}; on that square in {know:.0%} of belief boards (P={P}); clocks?")
        b.push(m)

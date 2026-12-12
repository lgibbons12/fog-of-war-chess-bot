"""Replay an arena game through an agent's belief (moves forced) and report, per our move:
P size, true board in P, frac of 512 belief boards where the played move leaves our king
capturable (risk) vs the safest legal move, true material. For the last K our-moves also asks
the agent what it would play now (seeded) and whether that move is truly safe."""
import sys, json, chess
sys.path.insert(0, '/home/user/fog-of-war-chess-bot')
from referee import FowBoard, observation
from bot.agents import REGISTRY

V = {1:1,2:3,3:3,4:5,5:9,6:0}
def mat(b, side):
    return sum(V[p.piece_type]*(1 if p.color==side else -1) for p in b.piece_map().values())

def kingbad(b, m, side):
    if not b.is_pseudo_legal(m): return None
    a = b.copy(stack=False); a.push(m); k = a.king(side)
    return k is None or a.is_attacked_by(not side, k)

def run(game, agent_name, lastk=3, seed=0):
    side = chess.WHITE if game['us']=='w' else chess.BLACK
    moves = game['moves'].split()
    b = FowBoard()
    ag = REGISTRY[agent_name](side, 180.0, 2.0, seed)
    ag.diag = False
    ours = [i for i in range(len(moves)) if (i%2==0)==(side==chess.WHITE)]
    print(f"== {game['id']} us={game['us']} opp={game['opp']} plies={len(moves)}")
    for i,u in enumerate(moves):
        ag.observe(observation(b, side))
        if b.turn == side:
            mv = chess.Move.from_uci(u)
            P = ag.enum.size
            tb = chess.Board(b.fen()) if hasattr(b,'fen') else b
            intrue = None
            try: intrue = (b.fen() in ag.enum) if P <= 300000 else None
            except Exception as e: intrue = 'err'
            samp = ag._boards(512)
            legal = ag.tracker.legal_moves()
            def risk(m):
                r=[kingbad(x,m,side) for x in samp]; r=[v for v in r if v is not None]
                return sum(r)/len(r) if r else None
            rk = risk(mv)
            minr = min((risk(m) for m in legal if risk(m) is not None), default=None)
            truebad = kingbad(b, mv, side)
            extra = ""
            if ours.index(i) >= len(ours)-lastk:
                ch = ag._select(float(sys.argv[-1]) if False else 170.0)
                extra = f" | agent now: {ch.uci()} truebad={kingbad(b,ch,side)} how={ag.counts}"
            print(f"ply {i:3d} {u:6s} P={P:7d} inP={intrue} risk={rk:.3f} minrisk={minr:.3f} truebad={truebad} mat={mat(b,side):+d}{extra}", flush=True)
            ag.record(mv)
            if ag.book is not None: ag.book.played_move(mv)
        b.push(chess.Move.from_uci(u))
    # final: who captures
    print("final mat", mat(b, side), "result board fen", b.fen())

if __name__ == '__main__':
    agent = sys.argv[1]; ids = sys.argv[3:]
    for line in open(sys.argv[2]):
        g = json.loads(line)
        if not ids or g['id'] in ids: run(g, agent)

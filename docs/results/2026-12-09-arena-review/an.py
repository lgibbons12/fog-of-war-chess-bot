import sys, chess
sys.path.insert(0,'/home/user/lgibbons12/fog-of-war-chess-bot')
from referee import FowBoard, observation
V={1:1,2:3,3:3,4:5,5:9,6:0}
def mat(b,c): return sum(V[p.piece_type]*(1 if p.color==c else -1) for p in b.piece_map().values())
for line in open(sys.argv[1]):
    gid,ver,opp,col,res,mv=line.strip().split('|'); mv=mv.split()
    us=chess.WHITE if col=='w' else chess.BLACK
    won=(res=='1-0')==(us==chess.WHITE)
    b=FowBoard(); mats=[]; info=None
    for i,u in enumerate(mv):
        m=chess.Move.from_uci(u)
        if b.turn==us and i==len(mv)-1 and not won:
            k=b.king(us); att=b.attackers(not us,k)
            obs=observation(b,us)
            vis=[chess.square_name(s)+('V' if obs[s]!='?' else 'H')+b.piece_at(s).symbol() for s in att]
            bb=b.copy(); bb.push(m); k2=bb.king(us); att2=bb.attackers(not us,k2) if k2 is not None else []
            obs2=observation(bb,us)
            vis2=[chess.square_name(s)+b.piece_at(s).symbol() if b.piece_at(s) else chess.square_name(s) for s in att2]
            # was the attacker2 visible to us before our move?
            vis2b=[chess.square_name(s)+('V' if obs[s]!='?' else 'H') for s in att2]
            lastopp=mv[i-1] if i>0 else None
            info=f"final={u} in_check_before={vis} after_attackers={vis2b} opp_last={lastopp} piece_moved={b.piece_at(m.from_square).symbol()}"
        b.push(m); mats.append(mat(b,us))
    n=len(mv)
    print(f"{gid} {ver} {opp:22s} {'W' if us else 'B'} {'WIN' if won else 'LOSS'} plies={n} mat@20={mats[min(19,n-1)]} @40={mats[min(39,n-1)]} min={min(mats)} max={max(mats)} end={mats[-2] if n>1 else 0}")
    if info: print('   ',info)

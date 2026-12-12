import sys, chess
sys.path.insert(0,'/home/user/lgibbons12/fog-of-war-chess-bot')
from referee import FowBoard, observation
V={1:1,2:3,3:3,4:5,5:9,6:0}
def mat(b,c): return sum(V[p.piece_type]*(1 if p.color==c else -1) for p in b.piece_map().values())
for line in open(sys.argv[1]):
    gid,ver,opp,col,res,mv=line.strip().split('|'); mv=mv.split()
    us=chess.WHITE if col=='w' else chess.BLACK
    b=FowBoard(); ms=[0]; ev=[]
    for i,u in enumerate(mv):
        m=chess.Move.from_uci(u); mover=b.turn
        cap=b.piece_at(m.to_square)
        if mover==us:
            # was our moved piece's destination attacked by hidden enemy?
            obs=observation(b,us)
        else:
            obsb=observation(b,us)
        b.push(m); ms.append(mat(b,us))
        if mover!=us and cap and V[cap.piece_type]>=3:
            # opponent captured our piece; was the capturer visible to us before the capture?
            fr=m.from_square
            ev.append(f"p{i+1} {u} took our {cap.symbol()} capturer {'VIS' if obsb[fr]!='?' else 'HID'}")
        if mover==us and cap and V[cap.piece_type]>=3:
            ev.append(f"p{i+1} we {u} took {cap.symbol()}")
        if mover==us and m.promotion: ev.append(f"p{i+1} we promote")
        if mover!=us and m.promotion: ev.append(f"p{i+1} OPP promotes {u}")
    print(gid,ver,opp,col,res)
    print('   ',' ; '.join(ev))

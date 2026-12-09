import sys, chess
sys.path.insert(0,'/home/user/lgibbons12/fog-of-war-chess-bot')
from referee import FowBoard
V={1:1,2:3,3:3,4:5,5:9,6:0}
for line in open(sys.argv[1]):
    g,ver,opp,col,res,mv=line.strip().split('|')
    if g!=sys.argv[2]: continue
    us=chess.WHITE if col=='w' else chess.BLACK; b=FowBoard(); out=[]
    for i,u in enumerate(mv.split()):
        b.push(chess.Move.from_uci(u))
        if (i+1)%6==0: out.append(f"{i+1}:{sum(V[p.piece_type]*(1 if p.color==us else -1) for p in b.piece_map().values())}")
    print(g,' '.join(out))

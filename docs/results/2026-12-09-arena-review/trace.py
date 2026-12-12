import sys, chess
sys.path.insert(0,'/home/user/lgibbons12/fog-of-war-chess-bot')
from referee import FowBoard, observation
gid=sys.argv[2]; sqs=sys.argv[3].split(','); a,bnd=int(sys.argv[4]),int(sys.argv[5])
for line in open(sys.argv[1]):
    g,ver,opp,col,res,mv=line.strip().split('|')
    if g!=gid: continue
    mv=mv.split(); us=chess.WHITE if col=='w' else chess.BLACK
    b=FowBoard()
    for i,u in enumerate(mv):
        if a<=i+1<=bnd:
            o=observation(b,us)
            print(f"before ply{i+1} {'US ' if b.turn==us else 'OPP'} {u}: ", ' '.join(f"{s}={o[chess.parse_square(s)]}({(b.piece_at(chess.parse_square(s)) or '-')})" for s in sqs))
        b.push(chess.Move.from_uci(u))

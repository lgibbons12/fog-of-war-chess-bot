import sys, json, chess, chess.engine
sys.path.insert(0,'/home/user/lgibbons12/fog-of-war-chess-bot')
from referee import FowBoard
eng=chess.engine.SimpleEngine.popen_uci('/usr/games/stockfish'); eng.configure({'Threads':4,'Hash':256})
out={}
for line in open(sys.argv[1]):
    g,ver,opp,col,res,mv=line.strip().split('|'); mv=mv.split()
    us=chess.WHITE if col=='w' else chess.BLACK
    b=FowBoard(); ev=[]
    for i,u in enumerate(mv):
        b.push(chess.Move.from_uci(u))
        sb=chess.Board(b.fen())
        if sb.king(not sb.turn) is None or sb.is_attacked_by(sb.turn, sb.king(not sb.turn)) or sb.king(sb.turn) is None:
            ev.append(None); continue
        try:
            info=eng.analyse(sb, chess.engine.Limit(time=0.12))
            s=info['score'].pov(us).score(mate_score=10000)
        except Exception as e:
            s=None
        ev.append(s)
    out[g]={'ver':ver,'opp':opp,'col':col,'moves':mv,'ev':ev}
    print(g, 'done', file=sys.stderr)
eng.quit()
json.dump(out,open(sys.argv[2],'w'))

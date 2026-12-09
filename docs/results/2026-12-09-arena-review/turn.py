import sys, json, chess
sys.path.insert(0,'/home/user/lgibbons12/fog-of-war-chess-bot')
from referee import FowBoard, observation
d=json.load(open(sys.argv[1]))
def cl(x): return None if x is None else max(-2000,min(2000,x))
for g,r in d.items():
    mv=r['moves']; ev=[cl(x) for x in r['ev']]; us=chess.WHITE if r['col']=='w' else chess.BLACK
    n=len(mv)
    # ev[i] = eval after ply i+1. our plies: white plies are i even (0-based) for white
    ours=[i for i in range(n) if (i%2==0)==(us==chess.WHITE)]
    valid=[(i,e) for i,e in enumerate(ev) if e is not None]
    last_eq=max((i+1 for i,e in valid if e>=0), default=0)
    mx=max(e for _,e in valid)
    # decisive: first ply after which eval stays <= -300 for rest (ignoring None)
    dec=None
    for k,(i,e) in enumerate(valid):
        if all(x<=-300 for _,x in valid[k:]): dec=i+1; break
    # biggest drops on our moves
    b=FowBoard(); drops=[]
    for i,u in enumerate(mv):
        if i in ours and i>0 and ev[i-1] is not None and ev[i] is not None:
            obs=observation(b,us)
            # opponent reply
            rep=mv[i+1] if i+1<n else None
            hid=None
            if rep:
                fr=chess.parse_square(rep[:2]); hid='HID' if obs[fr]=='?' else 'VIS'
            drops.append((ev[i]-ev[i-1], i+1, u, ev[i-1], ev[i], rep, hid))
        b.push(chess.Move.from_uci(u))
    drops.sort()
    pre_final=[e for e in ev[:-1] if e is not None][-1]
    print(f"{g} {r['ver']} {r['opp']} {r['col']} plies={n} max={mx} last>=0 @ply{last_eq} decisive@ply{dec} eval_before_final={pre_final}")
    for dd in drops[:3]:
        print(f"   ply{dd[1]} {dd[2]}: {dd[3]} -> {dd[4]} (drop {dd[0]}), reply {dd[5]} by {dd[6]} piece")
    # curve every 10 plies
    print('   curve:', ' '.join(f"{i+1}:{ev[i]}" for i in range(9,n,10)))

import sys, chess, time, json
sys.path.insert(0,'/home/user/fog-of-war-chess-bot')
from referee import FowBoard, observation
from bot.agents import REGISTRY
gid, agent = sys.argv[1], sys.argv[2]
for l in open('/tmp/bs/v13games.txt'):
    p=l.rstrip('\n').split('|')
    if p[0]!=gid: continue
    side=chess.WHITE if p[3]=='w' else chess.BLACK
    b=FowBoard(); ag=REGISTRY[agent](side,180.0,2.0,0); ag.diag=False
    lost=None; maxobs=0; tot=0
    for i,u in enumerate(p[5].split()):
        t=time.perf_counter(); ag.observe(observation(b,side)); dt=time.perf_counter()-t; maxobs=max(maxobs,dt); tot+=dt
        m=chess.Move.from_uci(u)
        if b.turn==side:
            sz=ag.enum.size; tf=b.board_fen()
            inP=None
            if 0<sz<=1_000_000 and (i%4==1 or i%4==0 or sz>200000):
                inP = tf in set(f.split(' ')[0] for f in ag.enum._pstate.all_positions())
            print(json.dumps(dict(ply=i,P=sz,inP=inP,obs_s=round(dt,2))), flush=True)
            ag.record(m)
        b.push(m)
    print("max observe s", round(maxobs,2), "total observe s", round(tot,2))

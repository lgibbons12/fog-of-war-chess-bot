import sys, chess, time, json
sys.path.insert(0,'/home/user/fog-of-war-chess-bot')
from referee import FowBoard, observation
from bot.agents import REGISTRY
gid, agent, clock = sys.argv[1], sys.argv[2], float(sys.argv[3])
for l in open('/tmp/bs/v13games.txt'):
    p=l.rstrip('\n').split('|')
    if p[0]!=gid: continue
    side=chess.WHITE if p[3]=='w' else chess.BLACK
    b=FowBoard(); ag=REGISTRY[agent](side,180.0,2.0,0); ag.diag=False
    mx=0; tot=0
    for i,u in enumerate(p[5].split()):
        ag._clock_left = clock
        t=time.perf_counter(); ag.observe(observation(b,side)); dt=time.perf_counter()-t; mx=max(mx,dt); tot+=dt
        m=chess.Move.from_uci(u)
        if b.turn==side: ag.record(m)
        b.push(m)
    print(agent, gid, 'clock', clock, 'max observe', round(mx,2), 'total', round(tot,2), 'final P', ag.enum.size)

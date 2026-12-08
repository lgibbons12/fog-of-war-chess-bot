import sys, json, chess, time, resource
sys.path.insert(0, '/home/user/fog-of-war-chess-bot')
from referee import FowBoard, observation
from bot.agents.misty_sf_agent import MistySfAgent
cap = int(sys.argv[1])
g=[json.loads(l) for l in open('/home/user/work/arena/games_v11a.jsonl') if 'fm9b4pkb' in l][0]
side=chess.WHITE; b=FowBoard(); ag=MistySfAgent(side,180.,2.,0,p_max_size=cap); ag.diag=False
worst=0; tot=0
for i,u in enumerate(g['moves'].split()):
    t=time.perf_counter(); ag.observe(observation(b,side)); dt=time.perf_counter()-t
    tot+=dt; worst=max(worst,dt)
    if b.turn==side:
        m=chess.Move.from_uci(u); ag.record(m); ag.book.played_move(m)
    b.push(chess.Move.from_uci(u))
print(cap, 'total observe s', round(tot,1), 'worst', round(worst,2), 'maxrss MB', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024)

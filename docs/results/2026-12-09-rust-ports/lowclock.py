import sys, chess, time, json, random, zlib
sys.path.insert(0,'/home/user/fow-port')
from referee import FowBoard, observation
from bot.agents import REGISTRY
gid, clock = sys.argv[1], float(sys.argv[2])
for l in open('/tmp/bs/v13games.txt'):
    p=l.rstrip('\n').split('|')
    if p[0]!=gid: continue
    side=chess.WHITE if p[3]=='w' else chess.BLACK
    b=FowBoard(); ag=REGISTRY['msf_om2tg'](side,180.0,2.0,0); ag.diag=False
    worst=(0,0,0,0); tot=[]
    obs=0.0
    for i,u in enumerate(p[5].split()):
        ag._clock_left = clock
        t=time.perf_counter(); ag.observe(observation(b,side)); obs+=time.perf_counter()-t
        m=chess.Move.from_uci(u)
        if b.turn==side:
            ag.sample_rng=random.Random(zlib.crc32(f"{gid}:{i}".encode()))
            if ag.book is not None:
                pm=ag.book.played_move; ag.book.played_move=lambda mv: None
            t=time.perf_counter(); ag._select(clock); st=time.perf_counter()-t
            if ag.book is not None: ag.book.played_move=pm
            tot.append(obs+st)
            if obs+st>worst[0]: worst=(round(obs+st,2),round(obs,2),round(st,2),i)
            obs=0.0
            ag.record(m)
            if ag.book is not None: ag.book.played_move(m)
        b.push(m)
    tot.sort()
    print(gid,'clock',clock,'worst move (total, observe, select, ply)',worst,'median',round(tot[len(tot)//2],2),'p90',round(tot[int(len(tot)*.9)],2),'moves',len(tot))

import sys, chess, random
sys.path.insert(0,'/home/user/fog-of-war-chess-bot')
from referee import FowBoard, observation
from bot.agents import REGISTRY
gid, target = sys.argv[1], int(sys.argv[2]); agent = sys.argv[3] if len(sys.argv)>3 else 'msf_cd_bc'
for l in open('/mnt/project-files/v12-review/v11-losses-and-v12-games.txt'):
    p=l.strip().split('|')
    if p[0]!=gid: continue
    side = chess.WHITE if p[3]=='w' else chess.BLACK
    b=FowBoard(); ag=REGISTRY[agent](side,180.0,2.0,0); ag.diag=False
    for i,u in enumerate(p[5].split()):
        m=chess.Move.from_uci(u)
        if b.turn==side:
            ag.observe(observation(b,side))
            if i==target:
                ag.diag=True
                for seed in range(3):
                    ag.sample_rng=random.Random(seed)
                    if ag.book is not None: pm=ag.book.played_move; ag.book.played_move=lambda x:None
                    ch=ag._select(120.0)
                    if ag.book is not None: ag.book.played_move=pm
                    ks=sorted(ag.last_keys.items(), key=lambda kv:-kv[1])[:6]
                    print('seed',seed,'chose',ch.uci(),'top keys',[(k.uci(),round(v,3)) for k,v in ks], 'raw', round(ag.last_rawmean.get(ch,0)))
                break
            ag.record(m)
            if ag.book is not None: ag.book.played_move(m)
        else:
            ag.observe(observation(b,side))
        b.push(m)

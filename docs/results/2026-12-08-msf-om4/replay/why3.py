import sys, chess, random
sys.path.insert(0,'/home/user/fog-of-war-chess-bot')
from referee import FowBoard, observation
from bot.agents import REGISTRY
gid, target = sys.argv[1], int(sys.argv[2])
for l in open('/mnt/project-files/v12-review/v11-losses-and-v12-games.txt'):
    p=l.strip().split('|')
    if p[0]!=gid: continue
    side = chess.WHITE if p[3]=='w' else chess.BLACK
    b=FowBoard(); ag=REGISTRY['msf_om1'](side,180.0,2.0,0); ag.diag=False
    ag.om_king=2000; ag.veto_visible=True
    for i,u in enumerate(p[5].split()):
        m=chess.Move.from_uci(u); ag.observe(observation(b,side))
        if b.turn==side:
            if i==target:
                for seed in range(2):
                    ag.sample_rng=random.Random(seed)
                    if ag.book is not None: ag.book.played_move=lambda x:None
                    ch=ag._select(120.0); print(gid, 'seed',seed,'chose',ch.uci(),'game move',u, ag.stats.get('vis_veto'))
                break
            ag.record(m)
            if ag.book is not None: ag.book.played_move(m)
        b.push(m)

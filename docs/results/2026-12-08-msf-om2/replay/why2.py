import sys, chess, random
sys.path.insert(0,'/home/user/fog-of-war-chess-bot')
from referee import FowBoard, observation
from bot.agents import REGISTRY
import bot.agents.misty_sf_agent as M
gid, target = sys.argv[1], int(sys.argv[2])
for l in open('/mnt/project-files/v12-review/v11-losses-and-v12-games.txt'):
    p=l.strip().split('|')
    if p[0]!=gid: continue
    side = chess.WHITE if p[3]=='w' else chess.BLACK
    b=FowBoard(); ag=REGISTRY['msf_cd_bc'](side,180.0,2.0,0); ag.diag=False
    for i,u in enumerate(p[5].split()):
        m=chess.Move.from_uci(u)
        ag.observe(observation(b,side))
        if b.turn==side:
            if i==target:
                ag.sample_rng=random.Random(0)
                orig=ag._risk; calls={}
                def risk(boards, mv):
                    r=orig(boards, mv)
                    if len(boards)>=400: calls[mv.uci()]=r[0]
                    return r
                ag._risk=risk
                if ag.book is not None: ag.book.played_move=lambda x:None
                ch=ag._select(120.0)
                ks=sorted(ag.last_keys.items(), key=lambda kv:-kv[1])
                print('chose',ch.uci())
                for k,v in ks[:12]: print(f'  {k.uci()} key={v:.3f} raw={ag.last_rawmean.get(k,0):.0f} king_risk_on_512={calls.get(k.uci())}')
                print('  chosen:', ch.uci(), 'key', round(ag.last_keys.get(ch,0),3), 'risk', calls.get(ch.uci()))
                break
            ag.record(m)
            if ag.book is not None: ag.book.played_move(m)
        b.push(m)

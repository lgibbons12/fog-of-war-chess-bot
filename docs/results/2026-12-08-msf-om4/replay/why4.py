import sys, chess, random
sys.path.insert(0,'/home/user/fog-of-war-chess-bot')
from referee import FowBoard, observation
from bot.agents import REGISTRY
moves, side_c, target = sys.argv[1].split(), sys.argv[2], int(sys.argv[3])
side = chess.WHITE if side_c=='w' else chess.BLACK
for name, kw in (('v12', dict(om=False)), ('om2', dict(om_king=2000, veto_soft=4.0)), ('om1_vis', dict(om_king=2000, veto_visible=True))):
    b=FowBoard(); ag=REGISTRY['msf_om1'](side,180.0,2.0,0); ag.diag=False
    if name=='v12': ag._om_w=None
    for k,v in kw.items():
        if k!='om': setattr(ag,k,v)
    for i,u in enumerate(moves):
        m=chess.Move.from_uci(u); ag.observe(observation(b,side))
        if b.turn==side:
            if i==target:
                res=[]
                for seed in range(3):
                    ag.sample_rng=random.Random(seed)
                    if ag.book is not None: pm=ag.book.played_move; ag.book.played_move=lambda x:None
                    ch=ag._select(120.0)
                    if ag.book is not None: ag.book.played_move=pm
                    a=b.copy(stack=False); a.push(ch); k=a.king(side)
                    res.append((ch.uci(), 'KINGCAP' if a.is_attacked_by(not side,k) else 'ok', dict(ag.counts)))
                print(name, res); break
            ag.record(m)
            if ag.book is not None: ag.book.played_move(m)
        b.push(m)

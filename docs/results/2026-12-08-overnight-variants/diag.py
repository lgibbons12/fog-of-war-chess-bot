"""For msf_cd's failed K items: belief king-risk (share of up to 4096 belief boards where the move
leaves our king capturable) for the chosen move, the safest move, and the true safe moves."""
import sys, json, chess, glob
sys.path.insert(0, '/home/user/fog-of-war-chess-bot')
from referee import FowBoard, observation
from bot.agents import REGISTRY
rows=[json.loads(l) for p in glob.glob('/home/user/work/quiz/res2/*.jsonl') for l in open(p)]
fail={(r['id'],r['ply']):r for r in rows if r.get('agent')=='msf_cd' and r['kind']=='K' and not r['ok']}
items={(it['id'],it['ply']):it for it in map(json.loads, open('/home/user/work/quiz/items.jsonl'))}
keys=sorted(fail)[int(sys.argv[1])::int(sys.argv[2])]
def kb(b,m,side):
    if not b.is_pseudo_legal(m): return None
    a=b.copy(stack=False); a.push(m); k=a.king(side); return k is None or a.is_attacked_by(not side,k)
for key in keys:
    it=items[key]; r=fail[key]; side=chess.WHITE if it['side']=='w' else chess.BLACK
    mv=it['moves'].split(); b=FowBoard(); ag=REGISTRY['msf_cd'](side,180.,2.,0); ag.diag=False
    for i,u in enumerate(mv):
        ag.observe(observation(b,side))
        if i==it['ply']:
            boards=ag._boards(4096); legal=list(b.generate_pseudo_legal_moves())
            def risk(m):
                v=[kb(x,m,side) for x in boards]; v=[t for t in v if t is not None]; return sum(v)/len(v) if v else 1
            rk={m.uci():risk(m) for m in legal}
            truesafe=[m.uci() for m in legal if not kb(b,m,side)]
            print(json.dumps(dict(id=key[0],ply=key[1],P=ag.enum.size,inP=(b.fen() in ag.enum) if ag.enum.size<=300000 else None,
              chosen=r['choice'],chosen_risk=round(rk[r['choice']],3),min_risk=round(min(rk.values()),3),
              truesafe_risk=round(min(rk[m] for m in truesafe),3) if truesafe else None)),flush=True)
            break
        if b.turn==side:
            m=chess.Move.from_uci(u); ag.record(m)
            if ag.book is not None: ag.book.played_move(m)
        b.push(chess.Move.from_uci(u))

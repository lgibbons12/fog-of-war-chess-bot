import json, glob
from collections import defaultdict
rows=defaultdict(dict); errs=[]
for fn in glob.glob('/tmp/bs/mq/msf_*.jsonl'):
    for l in open(fn):
        r=json.loads(l)
        if 'error' in r: errs.append(r); continue
        rows[(r['id'],r['ply'])][r['agent']]=r
A=['msf_om2','msf_om2t6','msf_om2t','msf_om2t10']
common=[k for k,v in rows.items() if all(a in v for a in A)]
print('errors',len(errs),[ (e['agent'],e['id'],e['error'][:80]) for e in errs])
print('positions judged by all 4:',len(common), 'games', sorted({k[0] for k in common}))
def cl(x): return max(-1500,min(1500,x)) if x is not None else 0
for a in A:
    rs=[rows[k][a] for k in common]
    kc=sum(r['res']=='kingcap' for r in rs)
    inP=[r['inP'] for r in rs if r['inP'] is not None]
    mean=sum(cl(r['sf']) for r in rs)/len(rs)
    # blunders vs true-board best of the four: eval drop >= 300 vs game move
    worse=sum(cl(r['sf'])<cl(r['game_sf'])-200 for r in rs); better=sum(cl(r['sf'])>cl(r['game_sf'])+200 for r in rs)
    t=[r['t'] for r in rs]; ot=[r['obs_t'] for r in rs]
    print(f"{a:11} kingcap {kc:2}  trueInP {sum(inP)}/{len(inP)}  mean true eval {mean:7.0f}  vs game move: better {better} worse {worse}  move s mean {sum(t)/len(t):.1f} max {max(t):.1f}  observe max {max(ot):.1f}")
gk=sum(rows[k]['msf_om2']['game_res']=='kingcap' for k in common); print('game moves (actual v13) kingcap',gk, 'mean', round(sum(cl(rows[k]['msf_om2']['game_sf']) for k in common)/len(common)))

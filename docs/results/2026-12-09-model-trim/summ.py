import json, glob, math, sys
ev=[]; done=0; err=0
for fn in sorted(glob.glob('/tmp/bs/surv/r*.jsonl')):
    for l in open(fn):
        r=json.loads(l)
        if r.get('done'): done+=1
        elif 'error' in r: err+=1
        elif 'size' in r: ev.append(r)
games={(r['id'],r['side']) for r in ev}
print(f"game-sides finished {done}, errors {err}; cap events {len(ev)} in {len(games)} game-sides")
ok=[r for r in ev if r['inP']]
print(f"true board in P before the trim: {len(ok)}/{len(ev)}")
def band(lo,hi): return [r for r in ok if lo<=r['size']<hi]
print(f"{'pre-trim |P|':>14} {'n':>4} {'uniform':>8} {'60/40':>7} {'80/20':>7} {'100/0':>7}  rank<=1M")
for lo,hi,name in [(0,2e6,'1M-2M'),(2e6,5e6,'2M-5M'),(5e6,1e12,'5M+'),(0,1e12,'all')]:
    rs=band(lo,hi)
    if not rs: continue
    m=lambda k: sum(r[k] for r in rs)/len(rs)
    inr=sum(r['rank'] is not None for r in rs)
    print(f"{name:>14} {len(rs):>4} {m('s0'):8.3f} {m('s60'):7.3f} {m('s80'):7.3f} {m('s100'):7.3f}  {inr}/{len(rs)}")
# per game-side: chance true board survives ALL cap events in the game (product)
from collections import defaultdict
g=defaultdict(list)
for r in ok: g[(r['id'],r['side'])].append(r)
for k in ['s0','s60','s80','s100']:
    print(k, 'mean P(survive every cap in the game) =', round(sum(math.prod(x[k] for x in v) for v in g.values())/len(g),3))
ranks=sorted(r['rank'] for r in ok if r['rank'] is not None)
if ranks:
    q=lambda p: ranks[min(len(ranks)-1,int(p*len(ranks)))]
    print('rank of true board among model top 1M: median',q(.5),'p75',q(.75),'p90',q(.9),'; outside top 1M:',sum(r['rank'] is None for r in ok))
print('worst for the model (rank > 600k or outside 1M):')
for r in ok:
    if r['rank'] is None or r['rank']>600000: print(' ',r['id'],r['side'],r['ply'],r['size'],r['rank'],{k:round(r[k],3) for k in ['s0','s60','s80','s100']})

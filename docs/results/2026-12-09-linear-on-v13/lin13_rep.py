import json,glob,collections
rows=[json.loads(l) for f in glob.glob('/tmp/bs/out9/*.jsonl') for l in open(f)]
rows=[r for r in rows if 'error' not in r and r['P']>96]
B=[(97,1000),(1000,10000),(10000,100000),(100000,400000),(400000,10**9)]
print('n positions with |P|>96:',len(rows), ' games:', len({r['id'] for r in rows}))
for w in ('trial','interim'):
    print('==',w)
    print('bucket      n    top32  top64  top96  top1000 | uniform96')
    for lo,hi in B:
        rs=[r for r in rows if lo<=r['P']<hi]
        if not rs: continue
        f=lambda k: sum(1 for r in rs if r[w] is not None and r[w]<k)/len(rs)
        u=sum(min(1,96/r['P']) for r in rs)/len(rs)
        print(f'{lo:>7}-{hi:<9} {len(rs):4d}  {f(32):.2f}  {f(64):.2f}  {f(96):.2f}  {f(1000):.2f}   | {u:.3f}')
    for lab,sub in (('won games',[r for r in rows if r['won']]),('lost games',[r for r in rows if not r['won']])):
        f=lambda k: sum(1 for r in sub if r[w] is not None and r[w]<k)/len(sub)
        print(f'  {lab}: n={len(sub)} top64 {f(64):.2f} top96 {f(96):.2f} top1000 {f(1000):.2f}')
ip=[r for r in rows if 'inP' in r]
print('true board in P (checked when |P|<=200k):', sum(r['inP'] for r in ip), '/', len(ip))

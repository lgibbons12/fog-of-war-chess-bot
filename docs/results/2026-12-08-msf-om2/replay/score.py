import json,sys,glob,collections
rows=[json.loads(l) for f in sys.argv[1:] for l in open(f)]
rows=[r for r in rows if 'error' not in r]
V=['bc','bc_soft','bc_soft_ok2000','om1','om1_soft_ok2000']
def val(x):
    if x['res']=='kingcap': return -10000
    return x['sf'] if x['sf'] is not None else 0
for kind in ('T','K','H'):
    rs=[r for r in rows if r.get('kind')==kind]
    if not rs: continue
    print(f'== kind {kind} n={len(rs)}')
    for v in V:
        avoided=sum(1 for r in rs if r[v]['move']!=r['bad'])
        kc=sum(1 for r in rs if r[v]['res']=='kingcap')
        better=sum(1 for r in rs if val(r[v])>val(r['bc'])+50); worse=sum(1 for r in rs if val(r[v])<val(r['bc'])-50)
        tin=sum(r[v]['true_in'] for r in rs); t=sum(r[v]['t'] for r in rs)/len(rs)
        print(f'{v:16s} avoided_bad={avoided:3d} kingcap={kc:3d} better_vs_bc={better:3d} worse_vs_bc={worse:3d} true_in96={tin:3d} mean_t={t:.2f}')

import json, sys, glob, collections, math
rows = [json.loads(l) for p in sys.argv[1:] for l in open(p)]
rows = [r for r in rows if 'agent' in r]
done = collections.Counter((r['id'], r['ply']) for r in rows)
names = sorted({r['agent'] for r in rows})
full = {k for k, c in done.items() if c == len(names)}
print(f"items graded by all {len(names)} configs: {len(full)}")
def ci(k, n):
    p = k / n; h = 1.96 * math.sqrt(p * (1 - p) / n) if n else 0
    return f"{k}/{n} = {p:.0%} (±{h:.0%})"
print(f"{'agent':16s} {'all':18s} {'K (king)':18s} {'H (heavy)':18s} {'ours':18s} {'mean s'}")
for a in names:
    rs = [r for r in rows if r['agent'] == a and (r['id'], r['ply']) in full]
    def sub(f):
        x = [r for r in rs if f(r)]; return ci(sum(r['ok'] for r in x), len(x))
    print(f"{a:16s} {sub(lambda r: True):18s} {sub(lambda r: r['kind']=='K'):18s} {sub(lambda r: r['kind']=='H'):18s} "
          f"{sub(lambda r: r['src']!='strong'):18s} {sum(r['t'] for r in rs)/max(1,len(rs)):.2f}")
# paired comparison vs msf_cd
base = {(r['id'], r['ply']): r['ok'] for r in rows if r['agent'] == 'msf_cd'}
for a in names:
    if a == 'msf_cd': continue
    w = l = 0
    for r in rows:
        if r['agent'] == a and (r['id'], r['ply']) in full:
            b = base[(r['id'], r['ply'])]
            w += r['ok'] and not b; l += b and not r['ok']
    print(f"{a}: fixes {w} items msf_cd fails, breaks {l} items msf_cd passes")

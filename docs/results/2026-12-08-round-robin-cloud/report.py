import json, math, glob, sys, collections, itertools
rows = []
for f in sorted(glob.glob(__import__('os').path.join(__import__('os').path.dirname(__file__), 'raw', 's*.jsonl'))):
    try:
        for l in open(f):
            l = l.strip()
            if l: rows.append(json.loads(l))
    except FileNotFoundError: pass
seen = {}; [seen.setdefault(r['gid'], r) for r in rows]; rows = list(seen.values())
if len(sys.argv) > 1:
    keep = set(open(sys.argv[1]).read().split()); rows = [r for r in rows if r['white'] in keep and r['black'] in keep]
C = sorted({r['white'] for r in rows} | {r['black'] for r in rows})
pts = collections.defaultdict(float); n = collections.defaultdict(int)
wdl = collections.defaultdict(lambda: [0,0,0]); reasons = collections.Counter(); fails = collections.Counter()
colw = collections.Counter()
for r in rows:
    if r['result'] == '*': fails[('referee', r['white']+'/'+r['black'])] += 1; continue
    w, b = r['white'], r['black']
    s = 1.0 if r['result'] == '1-0' else 0.0 if r['result'] == '0-1' else 0.5
    colw[r['result']] += 1
    for x, y, p in ((w, b, s), (b, w, 1 - s)):
        pts[(x, y)] += p; n[(x, y)] += 1
        wdl[x][0 if p == 1 else 1 if p == .5 else 2] += 1
    reason = r['reason']; reasons[reason] += 1
    low = reason.lower()
    if any(k in low for k in ('time', 'crash', 'illegal', 'exit', 'error', 'invalid', 'protocol', 'fail')):
        loser = b if s == 1.0 else w if s == 0.0 else '?'
        fails[(reason, loser)] += 1
def wilson(p, k, z=1.96):
    if k == 0: return (0, 1)
    d = 1 + z*z/k; c = (p + z*z/(2*k))/d; h = z*math.sqrt(p*(1-p)/k + z*z/(4*k*k))/d
    return max(0, c-h), min(1, c+h)
print(f'games: {sum(colw.values())}  (white {colw["1-0"]}, black {colw["0-1"]}, draws {colw["1/2-1/2"]})\n')
print('row vs column: score (games)')
print('%-10s' % '' + ''.join('%-14s' % c for c in C) + 'total   95% CI')
for a in C:
    line = '%-10s' % a
    for b in C:
        line += '%-14s' % ('-' if a == b else (f'{pts[(a,b)]:.1f}/{n[(a,b)]}' if n[(a,b)] else '.'))
    P = sum(pts[(a,b)] for b in C); N = sum(n[(a,b)] for b in C)
    lo, hi = wilson(P/N, N) if N else (0,1)
    line += f'{P/N*100:5.1f}% ({lo*100:.0f}-{hi*100:.0f}) n={N}' if N else ''
    print(line)
# Bradley-Terry Elo (MM algorithm, light prior: 1 draw vs a virtual 0-Elo player)
g = {c: 1.0 for c in C}
for _ in range(2000):
    for a in C:
        W = sum(pts[(a,b)] for b in C) + 0.5
        D = sum(n[(a,b)]/(g[a]+g[b]) for b in C if n[(a,b)]) + 1/(g[a]+1)
        g[a] = W / D
    m = sum(math.log(g[c]) for c in C)/len(C); g = {c: g[c]/math.exp(m) for c in C}
elo = {c: 400*math.log10(g[c]) for c in C}
# bootstrap CI for Elo
import random
games = [r for r in rows if r['result'] != '*']
def bt(gs):
    P = collections.defaultdict(float); N = collections.defaultdict(int)
    for r in gs:
        s = 1.0 if r['result']=='1-0' else 0.0 if r['result']=='0-1' else .5
        P[(r['white'],r['black'])]+=s; P[(r['black'],r['white'])]+=1-s; N[(r['white'],r['black'])]+=1; N[(r['black'],r['white'])]+=1
    h = {c:1.0 for c in C}
    for _ in range(300):
        for a in C:
            W = sum(P[(a,b)] for b in C)+.5; D = sum(N[(a,b)]/(h[a]+h[b]) for b in C if N[(a,b)]) + 1/(h[a]+1); h[a]=W/D
        m = sum(math.log(h[c]) for c in C)/len(C); h={c:h[c]/math.exp(m) for c in C}
    return {c:400*math.log10(h[c]) for c in C}
random.seed(0); boots = [bt([random.choice(games) for _ in games]) for _ in range(200)] if games else []
print('\nElo (Bradley-Terry, mean 0; 95% bootstrap CI)  W-D-L')
for c in sorted(C, key=lambda c: -elo[c]):
    bs = sorted(b[c] for b in boots); lo, hi = (bs[5], bs[-6]) if bs else (0,0)
    print(f'  {c:10s} {elo[c]:+6.0f}  [{lo:+.0f}, {hi:+.0f}]   {wdl[c][0]}-{wdl[c][1]}-{wdl[c][2]}')
print('\nend reasons:', dict(reasons.most_common()))
print('failures (reason, loser):', dict(fails) if fails else 'none')

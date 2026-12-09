"""Positions for the move-weighting replay (ADR 0070).
B = blunders in our v11-v15 arena losses: our move that dropped the true-board eval >= 200 cp
    while we were not already lost (eval before > -400). bad = the move played.
G = good-move retention: our moves in the same games, ply >= 16, eval before > -300, that changed
    the eval by less than 30 cp (move played was fine); up to 4 per game, evenly spaced.
T/K/H = the 137 items of docs/results/2026-12-08-msf-om4/replay/g_m.jsonl (turning moves, king items,
    hanging items) as they are.
Output rows: {id, side, moves, plies, kinds, bads} (one row per game)."""
import json, sys, collections
R = '../2026-12-09-arena-review/'
curves = {}
for f in [R + 'curves.json', R + 'v13curves.json', R + 'v14curves.json', 'v15curves.json']:
    curves.update(json.load(open(f)))
rows = collections.OrderedDict()
def add(gid, side, moves, ply, kind, bad):
    r = rows.setdefault(gid, dict(id=gid, side=side, moves=moves, plies=[], kinds={}, bads={}))
    if ply in r['kinds']:
        return
    r['plies'].append(ply); r['kinds'][ply] = kind; r['bads'][ply] = bad
nb = ng = 0
for gid, g in curves.items():
    side = g['col']; mv = g['moves']; ev = g['ev']
    ours = [i for i in range(len(mv)) if (i % 2 == 0) == (side == 'w')]
    good = []
    for i in ours:
        if i == 0 or i >= len(ev) or ev[i] is None or ev[i - 1] is None:
            continue
        before, after = ev[i - 1], ev[i]
        if before > -400 and after - before <= -200 and after > -9000:
            add(gid, side, ' '.join(mv), i, 'B', mv[i]); nb += 1
        elif i >= 16 and before > -300 and abs(after - before) < 30:
            good.append(i)
    if good:
        step = max(1, len(good) // 4)
        for i in good[::step][:4]:
            add(gid, side, ' '.join(mv), i, 'G', mv[i]); ng += 1
for l in open('../2026-12-08-msf-om4/replay/g_m.jsonl'):
    g = json.loads(l)
    for p in g.get('plies') or []:
        add(g['id'], g['side'], g['moves'], p, g['kinds'][str(p)], g['bads'][str(p)])
with open('items.jsonl', 'w') as f:
    for r in rows.values():
        r['kinds'] = {str(k): v for k, v in r['kinds'].items()}; r['bads'] = {str(k): v for k, v in r['bads'].items()}
        f.write(json.dumps(r) + '\n')
c = collections.Counter(k for r in rows.values() for k in r['kinds'].values())
print(len(rows), 'games', dict(c))

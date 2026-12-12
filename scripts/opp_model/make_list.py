"""Pick (game, observer side) pairs for gen.py, weighted toward strong opponents (ADR 0058).
Usage: make_list.py DATA_DIR elo.json OUT.jsonl N_PUBLIC
All NeuMan games (we observe, opponent Elo >= 1300) plus N_PUBLIC public pairs whose predicted side
is rated >= 1500, drawn with probability proportional to (elo - 1400)."""
import json
import os
import random
import sys

data, elo_path, out, n_pub = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
E = json.load(open(elo_path))
rng = random.Random(0)
pairs, ours = [], []
for name in sorted(os.listdir(os.path.join(data, 'arena'))):
    path = os.path.join(data, 'arena', name)
    g = json.load(open(path))
    if 'white' not in g or 'frames' not in g or len(g['frames']) < 12:
        continue
    if 'NeuMan' in (g['white'], g['black']):
        continue
    for obs, opp in (('w', g['black']), ('b', g['white'])):
        e = E.get(opp, 0)
        if e >= 1500:
            pairs.append(dict(path=path, side=obs, elo_opp=e, src='public'))
for name in sorted(os.listdir(os.path.join(data, 'arena-neuman'))):
    path = os.path.join(data, 'arena-neuman', name)
    g = json.load(open(path))
    if 'white' not in g or 'frames' not in g or 'NeuMan' not in (g['white'], g['black']) or len(g['frames']) < 12:
        continue
    obs = 'w' if g['white'] == 'NeuMan' else 'b'
    opp = g['black'] if obs == 'w' else g['white']
    if E.get(opp, 0) >= 1300:
        ours.append(dict(path=path, side=obs, elo_opp=E.get(opp, 0), src='ours'))
w = [p['elo_opp'] - 1400 for p in pairs]
chosen = set()
while len(chosen) < min(n_pub, len(pairs)):
    chosen.add(rng.choices(range(len(pairs)), weights=w)[0])
sel = [pairs[i] for i in sorted(chosen)] + ours
rng.shuffle(sel)
with open(out, 'w') as f:
    for p in sel:
        f.write(json.dumps(p) + '\n')
print(len(pairs), 'public candidates;', len(ours), 'ours; wrote', len(sel))

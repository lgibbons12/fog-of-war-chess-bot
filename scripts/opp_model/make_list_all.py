"""Every game-side whose hidden side is rated >= MIN, both sides of a game when both qualify (ADR 0058).
Usage: make_list_all.py GAMES_ROOT elo.json OUT.jsonl [MIN=1700] [SUBDIRS=data/arena,data/arena-neuman]
Paths in OUT are relative to GAMES_ROOT. Our (NeuMan) games: only our side observes, opponent >= 1300.
A game file seen under several subdirs is used once (by id)."""
import json
import os
import sys

root, elo_path, out = sys.argv[1], sys.argv[2], sys.argv[3]
lo = int(sys.argv[4]) if len(sys.argv) > 4 else 1700
subdirs = sys.argv[5].split(',') if len(sys.argv) > 5 else ['data/arena', 'data/arena-neuman']
E = json.load(open(elo_path))
seen, rows = set(), []
for sub in subdirs:
    d = os.path.join(root, sub)
    if not os.path.isdir(d):
        continue
    for name in sorted(os.listdir(d)):
        if not name.endswith('.json'):
            continue
        try:
            g = json.load(open(os.path.join(d, name)))
        except (OSError, ValueError):
            continue
        if 'white' not in g or 'frames' not in g or len(g['frames']) < 12 or g.get('id') in seen:
            continue
        seen.add(g.get('id'))
        rel = f'{sub}/{name}'
        if 'NeuMan' in (g['white'], g['black']):
            obs = 'w' if g['white'] == 'NeuMan' else 'b'
            opp = g['black'] if obs == 'w' else g['white']
            if E.get(opp, 0) >= 1300:
                rows.append(dict(path=rel, side=obs, elo_opp=E.get(opp, 0), opp=opp, src='ours'))
            continue
        for obs, opp in (('w', g['black']), ('b', g['white'])):
            if E.get(opp, 0) >= lo:
                rows.append(dict(path=rel, side=obs, elo_opp=E[opp], opp=opp, src='public'))
with open(out, 'w') as f:
    for r in rows:
        f.write(json.dumps(r) + '\n')
print(len(seen), 'games read;', len(rows), 'game-sides;', sum(r['src'] == 'ours' for r in rows), 'ours')

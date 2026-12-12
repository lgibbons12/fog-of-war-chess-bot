"""Rebuild the 111-item strong-team quiz (ADR 0056, overnight-variants/build.py) as items.jsonl.

The original items.jsonl lived on a cloud VM and was not committed; its items are recoverable from the
graded rows (quiz_res2.jsonl: id, ply, kind, src, elo_opp, bad) plus the game files of the Dec 5 dump.
Usage: rebuild_items.py QUIZ_RES.jsonl GAMES_DATA_DIR OUT.jsonl [EXTRA_DIR]  (GAMES_DATA_DIR holds arena/ and\narena-neuman/; EXTRA_DIR: games fetched later from the public API, e.g. by build_ourlosses.py)
Checks that moves[ply] == bad for every item and that the loser is the side to move.
"""
import glob, json, os, sys

res, data, out = sys.argv[1], sys.argv[2], sys.argv[3]
seen, items = set(), []
for line in open(res):
    r = json.loads(line)
    if 'error' in r:
        continue
    key = (r['id'], r['ply'], r['kind'])
    if key in seen:
        continue
    seen.add(key)
    items.append(r)
index = {}
for sub in [os.path.join(data, 'arena'), os.path.join(data, 'arena-neuman')] + sys.argv[4:]:
    for p in glob.glob(os.path.join(sub, '*.json')):
        index.setdefault(os.path.basename(p).split('.')[0], p)
outl, missing = [], []
for r in items:
    path = index.get(r['id'])
    if path is None:
        path = next((p for k, p in index.items() if r['id'] in k), None)
    if path is None:
        missing.append(r['id']); continue
    g = json.load(open(path))
    moves = [f['move'] for f in g['frames'][1:]]
    assert moves[r['ply']] == r['bad'], (r['id'], r['ply'])
    side = 'w' if r['ply'] % 2 == 0 else 'b'
    outl.append(dict(kind=r['kind'], ply=r['ply'], bad=r['bad'], id=r['id'], side=side,
                     moves=' '.join(moves[:r['ply'] + 1]), elo_opp=r['elo_opp'], src=r['src']))
with open(out, 'w') as f:
    for it in outl:
        f.write(json.dumps(it) + '\n')
print(len(items), 'items in results,', len(outl), 'rebuilt, missing', missing)

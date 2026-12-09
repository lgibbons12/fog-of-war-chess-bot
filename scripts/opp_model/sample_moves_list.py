"""Game-side list for gen_moves.py (ADR 0071): N rows from a gen.py list, 1600+ opponents first
(all of them if they fit), the rest at random; drops our test games (move_test_ids.txt).

Usage: sample_moves_list.py LIST N OUT [seed]"""
import json, random, sys, os
src, n, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
rng = random.Random(int(sys.argv[4]) if len(sys.argv) > 4 else 0)
test = set(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'move_test_ids.txt')).read().split())
rows = [json.loads(l) for l in open(src) if l.strip()]
rows = [r for r in rows if os.path.basename(r['path']).split('.')[0] not in test]
strong = [r for r in rows if (r.get('elo_opp') or 0) >= 1600]
rest = [r for r in rows if (r.get('elo_opp') or 0) < 1600]
rng.shuffle(strong); rng.shuffle(rest)
pick = (strong + rest)[:n]
rng.shuffle(pick)
with open(out, 'w') as f:
    for r in pick:
        f.write(json.dumps(r) + '\n')
print(f'{len(pick)} rows ({sum(1 for r in pick if (r.get("elo_opp") or 0) >= 1600)} vs 1600+), from {len(rows)}')

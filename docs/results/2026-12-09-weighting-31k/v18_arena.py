"""v17 (blend) / v18 (LightGBM) arena games: would v16's key have picked the turning moves?
Replays with v16's belief pipeline (gen_moves.py), then scores every legal move with v16's 0.7/0.3 key,
the blend and the LightGBM scorer (each x the soft king veto), and compares with the move actually played.
Usage: v18_arena.py DATA_DIR losses.tsv games.jsonl [OUT.txt]"""
import csv, glob, json, os, pickle, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import rerank as rr
from scripts.opp_model import train_moves as tm
from bot.move_scorer import TreeScorer

ms = TreeScorer.load()
BL = rr.V['mix: 0.25 mean+0.25 pmean+0.5 CVaR10 + hang']
V16 = rr.V['v16: 0.7 mean / 0.3 worst 3']


def lgbm(d):
    s = ms.predict(d['X']); lo, hi = s.min(), s.max()
    return (s - lo) / (hi - lo if hi > lo else 1)


KEYS = {'v16': V16, 'A': rr.V['A: wm 0.5 worst 10 + hang 0.05'], 'blend': BL, 'lgbm': lgbm}
ver = {json.loads(l)['id']: json.loads(l)['version'] for l in open(sys.argv[3])}
pos = []
for f in sorted(glob.glob(os.path.join(sys.argv[1], '*.pkl'))):
    for r in pickle.load(open(f, 'rb')):
        y = tm.labels(r); ok = ~np.isnan(y)
        if ok.sum() < 2:
            continue
        X, hand, _ = tm.featurize(r); nu = max(r['nu'], 1)
        d = dict(X=X, y=y, ok=ok, id=r['id'], gply=r['gply'], played=r['played'], moves=r['moves'],
                 hand=X[:, rr.F['hand']].astype(np.float64),
                 kshare=(np.asarray(r['ku']) + np.asarray(r['kk'])) / (nu + 2000))
        d['pick'] = {k: int(np.argmax(np.where(ok, rr.key(d, fn), -np.inf))) for k, fn in KEYS.items()}
        pos.append(d)
L = [f'{len(pos)} positions from {len({d["id"] for d in pos})} games (every own turn after the book)', '']
for v in ('v17', 'v18'):
    P = [d for d in pos if ver[d['id']] == v]
    own = 'blend' if v == 'v17' else 'lgbm'
    best = lambda d: np.nanmax(d['y'])
    reg = {k: np.mean([best(d) - d['y'][d['pick'][k]] for d in P]) for k in KEYS}
    pj = [d for d in P if d['played'] in d['moves'] and not np.isnan(d['y'][d['moves'].index(d['played'])])]
    rp = np.mean([best(d) - d['y'][d['moves'].index(d['played'])] for d in pj])
    agree = np.mean([d['moves'][d['pick'][own]] == d['played'] for d in P])
    agree16 = np.mean([d['moves'][d['pick']['v16']] == d['played'] for d in P])
    diff = [d for d in P if d['pick'][own] != d['pick']['v16']]
    better = sum(d['y'][d['pick'][own]] > d['y'][d['pick']['v16']] + 50 for d in diff)
    worse = sum(d['y'][d['pick'][own]] < d['y'][d['pick']['v16']] - 50 for d in diff)
    L.append(f'[{v} games, n={len(P)}] mean regret (cp): played {rp:.1f}; offline v16 {reg["v16"]:.1f}, A {reg["A"]:.1f}, blend {reg["blend"]:.1f}, LightGBM {reg["lgbm"]:.1f}')
    L.append(f'  offline {own} = game move in {agree:.0%}; offline v16 = game move in {agree16:.0%}; {own} and v16 differ in {len(diff)} positions: {own} better by >50 cp in {better}, worse in {worse}')
    dA = [d for d in P if d['pick']['A'] != d['pick']['v16']]
    L.append(f'  A and v16 differ in {len(dA)} positions: A better by >50 cp in {sum(d["y"][d["pick"]["A"]] > d["y"][d["pick"]["v16"]] + 50 for d in dA)}, worse in {sum(d["y"][d["pick"]["A"]] < d["y"][d["pick"]["v16"]] - 50 for d in dA)}')
    L.append('')
loss = list(csv.DictReader(open(sys.argv[2]), delimiter='\t'))
L.append('Turning moves: true-board cp after the move (our side; -1500 cap = losing/mate, -10000 = king capturable)')
L.append(f"  {'game':9s} {'ver':4s} {'ply':>4s} {'game move':15s} {'v16 key':15s} {'A 50/50':15s} {'blend':15s} {'LightGBM':15s} best")
for row in loss:
    tms = {w.strip(',') for w in row['turning_move'].split() if len(w.strip(',')) in (4, 5) and w[1].isdigit()}
    for d in [d for d in pos if d['id'] == row['id'] and d['played'] in tms]:
        c = lambda j: f"{d['moves'][j]}({d['y'][j]:+.0f})"
        jp = d['moves'].index(d['played']); jb = int(np.nanargmax(d['y']))
        L.append(f"  {row['id']:9s} {row['ver']:4s} {d['gply']:4d} {c(jp):15s} {c(d['pick']['v16']):15s} {c(d['pick']['A']):15s} {c(d['pick']['blend']):15s} {c(d['pick']['lgbm']):15s} {c(jb)}")
txt = '\n'.join(L); print(txt)
if len(sys.argv) > 4:
    open(sys.argv[4], 'w').write(txt + '\n')

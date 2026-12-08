import sys, json, glob, pickle, hashlib, random
import numpy as np, chess
sys.path.insert(0, '.')
from bot import opp_model as om
w = json.load(open('bot/data/opp_model.json'))['w']
h = lambda x: int(hashlib.sha256(x.encode()).hexdigest(), 16) % 100
rows = []
for f in sorted(glob.glob('/tmp/om/data/*.pkl')):
    for r in pickle.load(open(f, 'rb')):
        if r.get('wide') is not None and h(r['id']) < 15:
            rows.append(r)
print('test positions with 4,000-board samples:', len(rows), 'games', len({(r['id'], r['side']) for r in rows}))
buckets = [(97, 1000), (1000, 10000), (10000, 100000), (100000, 400000), (400000, 2000000)]
stat = {b: [] for b in buckets}
div = []
rng = random.Random(0)
for r in rows:
    side = chess.WHITE if r['side'] == 'w' else chess.BLACK
    enemy = not side
    mem = om.memory_from(r['last'], r['seen'], r['ply'])
    T = np.array(om.move_table(w, r['view'], mem, side, r['ply']), np.float64).reshape(64, 13)
    off = 0 if enemy == chess.WHITE else 6
    def score(codes):
        c = np.where(codes > 0, codes + off, 0)
        return T[np.arange(64), c].sum(-1)
    wide = r['wide'].astype(np.int64); true = r['boards'][0].astype(np.int64)
    s = score(wide); st = score(true[None])[0]
    P = r['size']
    frac = (s > st).mean()
    rank = frac * P
    for b in buckets:
        if b[0] <= P < b[1]:
            stat[b].append((rank < 1000, rank < 64, min(1, 1000 / P), 64 / P))
    if P > 4000:
        top = np.argsort(-s)[:64]; rnd = rng.sample(range(len(wide)), 64)
        def d(ix):
            X = wide[ix]; ham = (X[:, None, :] != X[None, :, :]).sum(-1)
            kings = len({int(np.argmax(x == 6)) for x in X})
            return ham[np.triu_indices(64, 1)].mean(), kings
        div.append(d(top) + d(rnd))
print(f"{'list size':>16} {'n':>5} {'top1000':>8} {'random':>7} {'top64':>6} {'random':>7}")
for b, v in stat.items():
    if v:
        a = np.array(v, float).mean(0)
        print(f"{b[0]:>7}-{b[1]:<8} {len(v):5d} {a[0]:8.2f} {a[2]:7.3f} {a[1]:6.2f} {a[3]:7.4f}")
D = np.array(div).mean(0)
print(f"diversity (|P|>4000, n={len(div)}): top64 mean squares differing {D[0]:.1f}, distinct enemy king squares {D[1]:.1f}; random64 {D[2]:.1f}, {D[3]:.1f}")

"""Calibration of the linear opponent model (and the net) as probabilities over Misty's belief P (ADR 0070).

Data: gen_pool.py chunks made with the 2,687-game linear model (pool = linear top 5,000 here cut to the
top 1,000 the bot uses, 32 uniform boards from P, true board, |P|).

Linear: p(b) = exp(s(b)) / Z with Z = sum over the pool + |P| x mean over the uniform draws of
exp(s) for draws outside the pool (unbiased estimate of the tail mass). Temperature T: p ~ exp(s / T).
Net: softmax over the pool only, so it is judged on positions whose pool holds the true board (and the
linear model is re-judged the same way for a fair comparison). Net numbers use held-out splits only.

Usage: calib.py POOL_DIR [POOL_DIR ...] > calib.txt
"""
import sys, os, glob, pickle, math, collections
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../..'))
sys.path.insert(0, REPO)
import numpy as np
import chess
from bot import opp_model as om
from bot.opp_nn import OppNN
from scripts.opp_model.train_linear import split_of

K = 1000
W = om.OppModel.load().w
nn = OppNN.load(os.environ.get('NN_JSON'))
BUCKETS = [(97, 1000), (1000, 10_000), (10_000, 100_000), (100_000, 10 ** 9)]


def bucket(n):
    for lo, hi in BUCKETS:
        if lo <= n < hi:
            return f'{lo}-{hi if hi < 10**9 else "inf"}'
    return None


def codes13(view, codes, enemy):
    """Misty 13-codes for hidden squares (enemy piece types), 0 for empty."""
    c = np.asarray(codes, np.int64).copy()
    off = 0 if enemy == chess.WHITE else 6
    c = np.where(c > 0, c + off, 0)
    return c


def lin_codes(T, hidden, boards13):
    sq = np.nonzero(hidden)[0]
    return T[sq[None, :], boards13[:, sq]].sum(1) if len(sq) else np.zeros(len(boards13))


rows = []
for d in sys.argv[1:]:
    for f in sorted(glob.glob(os.path.join(d, '*.pkl'))):
        rows += pickle.load(open(f, 'rb'))
print(f'positions loaded {len(rows)}', flush=True)

out = []
for r in rows:
    size = r['size']
    if size <= 96 or not r.get('in_p', True):
        continue
    side = chess.WHITE if r['side'] in (1, 'w', True) else chess.BLACK
    enemy = not side
    view = r['view'] if isinstance(r['view'], str) else ''.join(r['view'])
    mem = om.memory_from(r['last'], r['seen'], r['ply'])
    T = np.array(om.move_table(W, view, mem, side, r['ply'])).reshape(64, 13)
    hidden = np.array([c == '?' for c in view])
    pool = np.asarray(r['pool'])[:K]
    k = len(pool)
    s_pool = lin_codes(T, hidden, codes13(view, pool.T, enemy).T)
    s_uni = lin_codes(T, hidden, codes13(view, np.asarray(r['uni']).T, enemy).T)
    s_true = float(lin_codes(T, hidden, codes13(view, np.asarray(r['true'])[None, :].T, enemy).T)[0])
    tidx = r['tidx'] if (r['tidx'] is not None and 0 <= r['tidx'] < K) else -1
    out.append(dict(size=size, k=k, s_pool=s_pool, s_uni=s_uni, s_true=s_true, tidx=tidx, split=split_of(r), r=r,
                    side=side, view=view, mem=mem))
if not os.environ.get('CALIB_ALL'):
    out = [o for o in out if o['split'] != 'train']   # the linear model was fit on the train split
print(f'positions used (|P| > 96, true in P, held-out splits unless CALIB_ALL) {len(out)}', flush=True)


def probs(o, temp):
    sp = o['s_pool'] / temp; su = o['s_uni'] / temp; st = o['s_true'] / temp
    m = max(sp.max(), su.max(), st)
    ep = np.exp(sp - m)
    smin = sp.min()
    if o['size'] <= o['k']:
        tail = 0.0
    else:
        tail = o['size'] * np.mean(np.exp(su - m) * (su < smin)) if len(su) else 0.0
    Z = ep.sum() + tail
    return ep / Z, math.exp(st - m) / Z, tail / Z


def nll(temp, sel):
    return -np.mean([math.log(max(probs(o, temp)[1], 1e-300)) for o in sel])


temps = [0.5, 0.7, 0.85, 1.0, 1.2, 1.5, 2.0, 3.0]
print('\n== Linear model, full-belief probabilities (|P| > 96) ==')
print('temperature scan, mean -log p(true):', '  '.join(f'T={t}: {nll(t, out):.3f}' for t in temps))
best_t = min(temps, key=lambda t: nll(t, out))
print(f'best T = {best_t}; uniform baseline mean -log(1/|P|) = {np.mean([math.log(o["size"]) for o in out]):.3f}')

for temp in sorted({1.0, best_t}):
    print(f'\n-- T = {temp} --')
    edges = [1.0, 0.5, 0.2, 0.1, 0.05, 0.02, 0.01, 0.001, 0.0]
    exp_, obs_, cnt = collections.Counter(), collections.Counter(), collections.Counter()
    mass = collections.defaultdict(list)
    for o in out:
        p, pt, ptail = probs(o, temp)
        for lo, hi in zip(edges[1:], edges[:-1]):
            sel = (p >= lo) & (p < hi) if hi < 1.0 else (p >= lo)
            key = f'[{lo:g},{hi:g})'
            exp_[key] += float(p[sel].sum()); cnt[key] += int(sel.sum())
            if o['tidx'] >= 0 and sel[o['tidx']]:
                obs_[key] += 1
        b = bucket(o['size'])
        for top in (1, 8, 64, 96, 1000):
            mass[(b, top)].append((float(p[:top].sum()), 1.0 if 0 <= o['tidx'] < top else 0.0))
        mass[(b, 'p_true')].append((pt, 0))
    print('reliability (pool boards binned by p): bin, boards, expected trues (sum p), observed trues')
    for lo, hi in zip(edges[1:], edges[:-1]):
        key = f'[{lo:g},{hi:g})'
        print(f'  {key:14s} {cnt[key]:9d} {exp_[key]:9.1f} {obs_[key]:6d}')
    print('mass on the top-k vs how often the true board is there, by |P| (n positions):')
    print(f'  {"|P|":16s} {"n":>5s} ' + ' '.join(f'top{t:<5d} p/obs ' for t in (1, 8, 64, 96, 1000)) + ' median p(true)')
    for lo, hi in BUCKETS:
        b = bucket(lo)
        xs = mass[(b, 1)]
        if not xs:
            continue
        cells = []
        for t in (1, 8, 64, 96, 1000):
            a = np.array(mass[(b, t)])
            cells.append(f'{a[:, 0].mean():.3f}/{a[:, 1].mean():.3f}')
        pt = np.median([x[0] for x in mass[(b, 'p_true')]])
        print(f'  {b:16s} {len(xs):5d} ' + ' '.join(f'{c:13s}' for c in cells) + f' {pt:.2e}')

# --- pool-conditional: linear vs net on held-out positions whose pool holds the true board
held = [o for o in out if o['split'] != 'train' and o['tidx'] >= 0]
print(f'\n== Pool-conditional (true board in the linear top {K}), held-out splits, n = {len(held)} ==')
if nn is not None and held:
    for o in held:
        r = o['r']
        pool = np.asarray(r['pool'])[:K]
        boards = [om.board_from(o['view'], c, o['side']) for c in pool]
        o['s_nn'] = np.asarray(nn.scores(boards, o['s_pool'], o['view'], o['mem'], o['side'], r['ply'], o['size']))

    def cond(o, key, temp):
        s = o[key] / temp
        e = np.exp(s - s.max())
        return e / e.sum()

    for key in ('s_pool', 's_nn'):
        name = 'linear' if key == 's_pool' else 'net'
        scan = {t: -np.mean([math.log(cond(o, key, t)[o['tidx']]) for o in held]) for t in temps}
        bt = min(scan, key=scan.get)
        print(f'{name}: mean -log q(true) by T: ' + '  '.join(f'{t}: {v:.3f}' for t, v in scan.items()) + f'  -> best T {bt}')
        for temp in sorted({1.0, bt}):
            edges = [1.0, 0.5, 0.2, 0.1, 0.05, 0.02, 0.01, 0.001, 0.0]
            e_, ob, c_ = collections.Counter(), collections.Counter(), collections.Counter()
            top1 = []
            for o in held:
                q = cond(o, key, temp)
                top1.append((q.max(), 1.0 if int(np.argmax(q)) == o['tidx'] else 0.0))
                for lo, hi in zip(edges[1:], edges[:-1]):
                    sel = (q >= lo) & (q < hi) if hi < 1.0 else (q >= lo)
                    k_ = f'[{lo:g},{hi:g})'
                    e_[k_] += float(q[sel].sum()); c_[k_] += int(sel.sum())
                    if sel[o['tidx']]:
                        ob[k_] += 1
            t1 = np.array(top1)
            print(f'  {name} T={temp}: top-1 mean prob {t1[:, 0].mean():.3f} vs top-1 correct {t1[:, 1].mean():.3f}; '
                  'bins (boards, expected, observed): ' +
                  '; '.join(f'{k_} {c_[k_]} {e_[k_]:.1f} {ob[k_]}' for k_ in e_ if c_[k_]))

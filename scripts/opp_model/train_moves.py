"""Learned move scorer (ADR 0071): features, splits, training and comparison.

Usage: train_moves.py OUT_DIR DATA_DIR [DATA_DIR ...]
Env: MS_MODELS=mlp,lgbm,set (default mlp,lgbm), MS_TAU (label softmax temperature, cp, default 100),
     MS_EPOCHS (mlp, default 30), MS_MIN_SPREAD (skip positions whose labelled moves all lie within this
     many cp, default 30), MS_THREADS.

Data: gen_moves.py chunks. Label = each legal move's Stockfish value on the TRUE board (our side, cp,
clipped to +-CAP, king capturable = -CAP). Every model scores all moves of a position; the pick is the
argmax. Metrics on held-out positions: mean regret of the pick vs the best labelled move (cp), how often
the pick loses > 200 cp, and the same for the hand scores (v16 = 0.7 mean + 0.3 worst 3; variant A of
ADR 0070). Splits: train_linear.py's (3 strong teams held out, test = game hash < 15, val < 30).
Runtime exports: mlp -> JSON of weight matrices (NumPy forward, bot-side); lgbm -> model text (dumped to
JSON trees for a NumPy walker if it wins).
"""
from __future__ import annotations

import glob
import json
import math
import os
import pickle
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.opp_model.train_linear import HOLDOUT_TEAMS, game_hash  # noqa: E402

CAP = 1500.0
VAL = {0: 0, 1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}
TAU = float(os.environ.get('MS_TAU', '100'))
MIN_SPREAD = float(os.environ.get('MS_MIN_SPREAD', '30'))


def split_of(r):
    if os.environ.get('MS_FAKE_SPLIT'):   # smoke tests on a handful of games only
        return ('train', 'train', 'val', 'test')[(r.get('gply', r['ply']) // 4) % 4]
    if r.get('opp') in HOLDOUT_TEAMS:
        return 'team'
    h = game_hash(r['id'])
    return 'test' if h < 15 else ('val' if h < 30 else 'train')


def pos_weight(r):
    e = r.get('elo') or 1500
    return min(1.5, max(0.25, (e - 1300) / 400))


def board_probs(r):
    """Full-belief probability of each of the 96 boards (ADR 0070): model-top boards exp(s)/Z, uniform
    boards share the remaining mass by self-normalised importance weights."""
    lin = np.asarray(r['lin'], np.float64)
    top = np.asarray(r['top'], bool)
    n = len(lin)
    if not top.any():
        return np.full(n, 1.0 / n)
    m = max(lin.max(), r['pool_lse'])
    uni = lin[~top]
    tail = 0.0
    if r['size'] > r['pool_k'] and len(uni):
        tail = r['size'] * np.mean(np.exp(uni - m) * (uni < r['pool_min']))
    Z = math.exp(r['pool_lse'] - m) + tail
    p = np.zeros(n)
    p[top] = np.exp(lin[top] - m) / Z
    rest = max(0.0, 1.0 - p.sum())
    if (~top).any():
        e = np.exp(uni - uni.max())
        p[~top] = rest * e / e.sum()
    return p / p.sum()


def cvar(v, w, a):
    o = np.argsort(v, kind='stable')
    cw = np.cumsum(w[o])
    keep = cw - w[o] < a
    ww = w[o][keep].copy()
    over = cw[keep][-1] - a
    if over > 0:
        ww[-1] -= over
    return float((v[o][keep] * ww).sum() / max(ww.sum(), 1e-12))


FEATS = ['mean', 'w1', 'w3', 'w10', 'q10', 'q25', 'q50', 'pmean', 'pcvar10', 'pcvar25', 'zero', 'one',
         'rawmean', 'prawmean', 'hand', 'handA', 'ku', 'hu', 'kk', 'hk', 'k200', 'h200', 'netloss',
         'hang_net_u', 'p1', 'p2', 'p3', 'p4', 'p5', 'p6', 't0', 't1', 't2', 't3', 't4', 't5',
         'logP', 'ply', 'nmoves', 'topmass', 'nvalid',
         'd_hand', 'd_mean', 'd_pmean', 'd_w3', 'd_pcvar10', 'rank_hand', 'rank_pmean']


def featurize(r):
    """(X [M, F], hand keys v16 [M], variant-A keys [M]) for one position."""
    V = np.asarray(r['V'], np.float64)
    R = np.clip(np.asarray(r['R'], np.float64), -2000, 2000) / 1000.0
    p = board_probs(r)
    nm = V.shape[1]
    nu = max(r['nu'], 1)
    rows, hand, handA = [], np.zeros(nm), np.zeros(nm)
    for j in range(nm):
        ok = ~np.isnan(V[:, j])
        if not ok.any():
            rows.append(None); hand[j] = handA[j] = -9; continue
        v = V[ok, j]; w = p[ok] / p[ok].sum(); raw = R[ok, j]
        s = np.sort(v)
        w1, w3, w10 = s[0], s[:3].mean(), s[:10].mean()
        mean = v.mean()
        hand[j] = 0.7 * mean + 0.3 * s[:max(1, round(len(v) / 32))].mean()
        net = max(0, VAL[int(r['piece'][j])] - VAL[int(r['took'][j])])
        hshare = r['hu'][j] / nu
        handA[j] = 0.5 * mean + 0.5 * w10 - 0.05 * hshare * net
        f = [mean, w1, w3, w10, np.quantile(v, 0.1), np.quantile(v, 0.25), np.quantile(v, 0.5),
             float((v * w).sum()), cvar(v, w, 0.10), cvar(v, w, 0.25), float((v == 0).mean()), float((v == 1).mean()),
             raw.mean(), float((raw * w).sum()), hand[j], handA[j],
             r['ku'][j] / nu, hshare, r['kk'][j] / 2000, r['hk'][j] / 2000, r['k200'][j] / 200, r['h200'][j] / 200,
             net / 9, hshare * net / 9]
        f += [1.0 if int(r['piece'][j]) == t else 0.0 for t in range(1, 7)]
        f += [1.0 if int(r['took'][j]) == t else 0.0 for t in range(0, 6)]
        f += [math.log10(max(r['size'], 1)) / 6, r['ply'] / 100, nm / 40, float(p[np.asarray(r['top'], bool)].sum()),
              ok.mean()]
        rows.append(f)
    base = [x for x in rows if x is not None]
    fill = np.mean(base, 0) if base else np.zeros(len(FEATS) - 7)
    X = np.array([x if x is not None else fill for x in rows], np.float32)
    # relative-to-position features
    def rel(col):
        c = X[:, FEATS.index(col)]
        return c - c.max()
    extra = np.stack([rel('hand'), rel('mean'), rel('pmean'), rel('w3'), rel('pcvar10'),
                      np.argsort(np.argsort(-X[:, FEATS.index('hand')])) / max(nm - 1, 1),
                      np.argsort(np.argsort(-X[:, FEATS.index('pmean')])) / max(nm - 1, 1)], 1)
    return np.concatenate([X, extra.astype(np.float32)], 1), hand, handA


def labels(r):
    t = np.array([np.nan if x is None else x for x in r['true']], np.float64)
    return np.clip(t, -CAP, CAP)


def load(dirs, cache=None):
    files = sorted(f for d in dirs for f in glob.glob(os.path.join(d, '**', '*.pkl'), recursive=True))
    out = []
    for f in files:
        try:
            rows = pickle.load(open(f, 'rb'))
        except Exception as e:
            print('bad chunk', f, e, file=sys.stderr); continue
        for r in rows:
            y = labels(r)
            ok = ~np.isnan(y)
            if ok.sum() < 2 or (y[ok].max() - y[ok].min()) < MIN_SPREAD:
                continue
            X, hand, handA = featurize(r)
            extra = {}
            if 'set' in os.environ.get('MS_MODELS', 'mlp,lgbm'):
                p = board_probs(r)
                V = np.asarray(r['V'], np.float32)
                extra['B'] = np.stack([np.nan_to_num(V, nan=0.5),
                                       np.clip(np.asarray(r['R'], np.float32), -2000, 2000) / 1000.0,
                                       np.broadcast_to(np.log(p + 1e-9)[:, None] / 10, V.shape),
                                       np.broadcast_to(np.asarray(r['top'], np.float32)[:, None], V.shape),
                                       (~np.isnan(V)).astype(np.float32)], -1).astype(np.float32)   # [nb, nm, 5]
                extra['p'] = p.astype(np.float32)
            out.append(dict(X=X, y=y, ok=ok, hand=hand, handA=handA, split=split_of(r), w=pos_weight(r), **extra,
                            id=r['id'], ply=r.get('gply', r['ply']), size=r['size'], played=r.get('played'),
                            moves=r['moves']))
    return out


def regret(pos, scores):
    """(mean regret cp, share of picks losing > 200 cp, share of picks leaving the king capturable)."""
    reg, big, kc = [], 0, 0
    for d, s in zip(pos, scores):
        s = np.where(d['ok'], s, -np.inf)
        j = int(np.argmax(s))
        best = np.nanmax(d['y'])
        reg.append(best - d['y'][j])
        big += (best - d['y'][j]) > 200
        kc += d['y'][j] <= -CAP
    n = max(len(reg), 1)
    return float(np.mean(reg)), big / n, kc / n


# ---------------- MLP (PyTorch, listwise softmax) ----------------
def train_mlp(tr, va, nf, hidden=64, epochs=30, lr=2e-3, wd=1e-4):
    import torch
    torch.manual_seed(0)
    mu = np.concatenate([d['X'] for d in tr]).mean(0); sd = np.concatenate([d['X'] for d in tr]).std(0) + 1e-6
    net = torch.nn.Sequential(torch.nn.Linear(nf, hidden), torch.nn.ReLU(), torch.nn.Linear(hidden, hidden // 2),
                              torch.nn.ReLU(), torch.nn.Linear(hidden // 2, 1))
    opt = torch.optim.AdamW(net.parameters(), lr=lr, weight_decay=wd)

    def tens(d):
        return (torch.tensor((d['X'] - mu) / sd), torch.tensor(np.nan_to_num(d['y'], nan=-CAP)),
                torch.tensor(d['ok']))

    trt = [tens(d) + (d['w'],) for d in tr]
    vat = [tens(d) for d in va]
    best, best_state, bad = 1e9, None, 0
    for ep in range(epochs):
        net.train()
        perm = np.random.default_rng(ep).permutation(len(trt))
        for b in range(0, len(perm), 64):
            loss = 0.0
            for i in perm[b:b + 64]:
                x, y, ok, w = trt[i]
                s = net(x).squeeze(-1)[ok]
                t = torch.softmax(y[ok] / TAU, 0)
                loss = loss - w * (t * torch.log_softmax(s, 0)).sum()
            opt.zero_grad(); (loss / len(perm[b:b + 64])).backward(); opt.step()
        net.eval()
        with torch.no_grad():
            sc = [net(x).squeeze(-1).numpy() for x, _, _ in vat]
        m = regret(va, sc)[0]
        if m < best - 0.1:
            best, bad = m, 0
            best_state = {k: v.clone() for k, v in net.state_dict().items()}
        else:
            bad += 1
            if bad >= 6:
                break
        print(f'  mlp epoch {ep} val regret {m:.1f}', file=sys.stderr, flush=True)
    net.load_state_dict(best_state)
    W = {k: v.numpy().tolist() for k, v in net.state_dict().items()}
    model = dict(kind='mlp', mu=mu.tolist(), sd=sd.tolist(), state=W, feats=FEATS)
    return model, lambda d: mlp_np(model, d['X'])


def mlp_np(model, X):
    s = model['state']
    h = (X - np.asarray(model['mu'])) / np.asarray(model['sd'])
    h = np.maximum(h @ np.asarray(s['0.weight']).T + s['0.bias'], 0)
    h = np.maximum(h @ np.asarray(s['2.weight']).T + s['2.bias'], 0)
    return (h @ np.asarray(s['4.weight']).T + s['4.bias']).ravel()


# ---------------- LightGBM lambdarank ----------------
def train_lgbm(tr, va):
    import lightgbm as lgb

    def mk(ds):
        X = np.concatenate([d['X'][d['ok']] for d in ds])
        # relevance grades from true-board cp: 0..15 by regret vs the position's best
        ys, grp, w = [], [], []
        for d in ds:
            y = d['y'][d['ok']]
            reg = y.max() - y
            ys.append(np.clip(15 - np.floor(reg / 50), 0, 15).astype(int))
            grp.append(len(y)); w.append(d['w'])
        return X, np.concatenate(ys), grp, np.array(w)

    Xt, yt, gt, wt = mk(tr)
    Xv, yv, gv, wv = mk(va)
    dt = lgb.Dataset(Xt, yt, group=gt)
    dt.set_weight(np.repeat(wt, gt))
    dv = lgb.Dataset(Xv, yv, group=gv, reference=dt)
    params = dict(objective='lambdarank', metric='ndcg', ndcg_eval_at=[1, 3], learning_rate=0.05, num_leaves=31,
                  min_data_in_leaf=50, feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, lambda_l2=1.0,
                  label_gain=list(range(16)), verbose=-1, num_threads=int(os.environ.get('MS_THREADS', '4')))
    bst = lgb.train(params, dt, 2000, valid_sets=[dv], callbacks=[lgb.early_stopping(100, verbose=False)])
    return bst, lambda d: bst.predict(d['X'])


# ---------------- set encoder (DeepSets over the boards of each move) ----------------
def train_set(tr, va, nf, epochs=20, lr=2e-3):
    import torch
    torch.manual_seed(0)
    mu = np.concatenate([d['X'] for d in tr]).mean(0); sd = np.concatenate([d['X'] for d in tr]).std(0) + 1e-6

    class Net(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.phi = torch.nn.Sequential(torch.nn.Linear(5, 32), torch.nn.ReLU(), torch.nn.Linear(32, 16), torch.nn.ReLU())
            self.rho = torch.nn.Sequential(torch.nn.Linear(16 * 3 + nf, 64), torch.nn.ReLU(), torch.nn.Linear(64, 1))

        def forward(self, B, p, X):
            # B [nb, nm, 5], p [nb], X [nm, nf]
            h = self.phi(B)                                   # [nb, nm, 16]
            valid = B[..., 4:5]
            mean = (h * valid).sum(0) / valid.sum(0).clamp(min=1)
            pw = (h * valid * p[:, None, None]).sum(0) / (valid * p[:, None, None]).sum(0).clamp(min=1e-9)
            mx = (h * valid - 1e3 * (1 - valid)).max(0).values
            return self.rho(torch.cat([mean, pw, mx, X], -1)).squeeze(-1)

    net = Net()
    opt = torch.optim.AdamW(net.parameters(), lr=lr, weight_decay=1e-4)
    T = lambda d: (torch.tensor(d['B']), torch.tensor(d['p']), torch.tensor((d['X'] - mu) / sd),
                   torch.tensor(np.nan_to_num(d['y'], nan=-CAP)), torch.tensor(d['ok']))
    trt = [T(d) + (d['w'],) for d in tr]; vat = [T(d) for d in va]
    best, best_state, bad = 1e9, None, 0
    for ep in range(epochs):
        net.train()
        perm = np.random.default_rng(ep).permutation(len(trt))
        for b in range(0, len(perm), 32):
            loss = 0.0
            for i in perm[b:b + 32]:
                B, p, X, y, ok, w = trt[i]
                sc = net(B, p, X)[ok]
                loss = loss - w * (torch.softmax(y[ok] / TAU, 0) * torch.log_softmax(sc, 0)).sum()
            opt.zero_grad(); (loss / len(perm[b:b + 32])).backward(); opt.step()
        net.eval()
        with torch.no_grad():
            m = regret(va, [net(B, p, X).numpy() for B, p, X, _, _ in vat])[0]
        print(f'  set epoch {ep} val regret {m:.1f}', file=sys.stderr, flush=True)
        if m < best - 0.1:
            best, bad, best_state = m, 0, {k: v.clone() for k, v in net.state_dict().items()}
        else:
            bad += 1
            if bad >= 5:
                break
    net.load_state_dict(best_state); net.eval()

    def fn(d):
        with torch.no_grad():
            return net(torch.tensor(d['B']), torch.tensor(d['p']), torch.tensor((d['X'] - mu) / sd)).numpy()
    return net, fn


def main():
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    pos = load(sys.argv[2:])
    by = {s: [d for d in pos if d['split'] == s] for s in ('train', 'val', 'test', 'team')}
    print(f'positions: ' + ', '.join(f'{k} {len(v)}' for k, v in by.items()) + f'  ({time.time() - t0:.0f}s)', flush=True)
    nf = pos[0]['X'].shape[1]
    lines = []
    def report(name, fn):
        cells = []
        for s in ('val', 'test', 'team'):
            if by[s]:
                m, b, k = regret(by[s], [fn(d) for d in by[s]])
                cells.append(f'{s} {m:6.1f} cp / {100 * b:4.1f}% >200 / {100 * k:4.1f}% kingcap')
        line = f'{name:22s} ' + ' | '.join(cells)
        print(line, flush=True); lines.append(line)
    report('v16 hand (0.7/0.3)', lambda d: d['hand'])
    report('variant A (ADR 0070)', lambda d: d['handA'])
    report('oracle (true best)', lambda d: np.nan_to_num(d['y'], nan=-9e9))
    models = os.environ.get('MS_MODELS', 'mlp,lgbm').split(',')
    if 'mlp' in models and by['train']:
        model, fn = train_mlp(by['train'], by['val'] or by['test'], nf, epochs=int(os.environ.get('MS_EPOCHS', '30')))
        json.dump(model, open(out / 'mlp.json', 'w'))
        report('mlp 64-32', fn)
    if 'lgbm' in models and by['train']:
        bst, fn = train_lgbm(by['train'], by['val'] or by['test'])
        bst.save_model(str(out / 'lgbm.txt'))
        report(f'lgbm rank ({bst.best_iteration} trees)', fn)
        imp = sorted(zip(bst.feature_importance('gain'), FEATS), reverse=True)[:15]
        lines.append('lgbm top features (gain): ' + ', '.join(f'{n} {g:.0f}' for g, n in imp))
        print(lines[-1])
    if 'set' in models and by['train']:
        import torch
        net, fn = train_set(by['train'], by['val'] or by['test'], nf, epochs=int(os.environ.get('MS_EPOCHS', '20')))
        torch.save(net.state_dict(), out / 'set.pt')
        report('set encoder (DeepSets)', fn)
    (out / 'report.txt').write_text('\n'.join(lines) + '\n')


if __name__ == '__main__':
    main()

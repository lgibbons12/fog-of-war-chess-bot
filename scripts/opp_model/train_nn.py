"""Stage-1b neural reranker (ADR 0063): reorders the linear model's top pool to choose the Stockfish boards.

Usage: train_nn.py OUT_DIR POOL_DIR [POOL_DIR ...]      (dev only: NumPy + PyTorch)

Data: gen_pool.py chunks (per position: the linear model's top-1,000 boards of Misty's P, their linear
scores, the index of the true board in that pool or -1).
Objective: at each position whose pool holds the true board, softmax over the pool (training: the true
board, the linear top 96 and up to 160 more random pool boards; evaluation: the whole pool); minimise the
cross-entropy of the true board; positions weighted by the hidden side's rating as in train_linear.py.
Same splits as train_linear.py (3 strong teams held out, test = game hash < 15, val < 30).

Net (numpy-deployable): s(board) = lin + MLP([EmbeddingBag(features) ; dense context]),
features = bot/opp_model.py sparse features (1,530, threat inputs included), dense context = linear score
relative to the pool's best, pool rank fraction, log |P|, pool-consensus of the board's hidden pieces,
hidden enemy piece count.
"""
from __future__ import annotations

import glob
import json
import math
import os
import pickle
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import chess
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from bot import opp_model as om  # noqa: E402
from scripts.opp_model.train_linear import split_of, pos_weight  # noqa: E402

N_TRAIN_NEG_TOP = 96
N_TRAIN_NEG_RAND = int(os.environ.get('NN_NEG_RAND', '160'))
N_DENSE = 6


def consensus(pool: np.ndarray, boards: np.ndarray) -> np.ndarray:
    """Mean and min over each board's hidden enemy pieces of log frequency of (square, type) in the pool."""
    k = len(pool)
    freq = np.zeros((64, 7), np.float32)
    for t in range(1, 7):
        freq[:, t] = (pool == t).sum(0)
    lf = np.log((freq + 0.5) / (k + 1.0))
    sq = np.arange(64)
    vals = lf[sq[None, :], boards]                      # [n, 64]
    occ = boards > 0
    cnt = np.maximum(occ.sum(1), 1)
    mean = (vals * occ).sum(1) / cnt
    mn = np.where(occ, vals, 0.0).min(1)
    return np.stack([mean, mn], 1).astype(np.float32)


def dense_feats(r: dict, sel: np.ndarray, boards: np.ndarray, lin: np.ndarray) -> np.ndarray:
    k = len(r['pool'])
    lmax = float(r['lin'][0]) if len(r['lin']) else 0.0
    cons = consensus(r['pool'], boards)
    rank = np.where(sel >= 0, sel, k).astype(np.float32) / max(k, 1)
    return np.concatenate([
        np.clip(lin - lmax, -20, 0)[:, None] / 5.0,
        rank[:, None],
        np.full((len(sel), 1), math.log10(max(r['size'], 1)) / 6.0, np.float32),
        cons / 5.0,
        (boards > 0).sum(1, keepdims=True).astype(np.float32) / 16.0,
    ], 1).astype(np.float32)


def featurize_position(r: dict, full: bool, rng: np.random.Generator):
    """Candidates of one position: (sparse idx, val, ptr, dense, lin, target index, pool index of each)."""
    k = len(r['pool'])
    if full:
        sel = np.arange(k)
    else:
        rest = np.arange(min(N_TRAIN_NEG_TOP, k), k)
        extra = rng.choice(rest, min(N_TRAIN_NEG_RAND, len(rest)), replace=False) if len(rest) else rest
        sel = np.concatenate([np.arange(min(N_TRAIN_NEG_TOP, k)), np.sort(extra)])
        if r['tidx'] >= 0 and r['tidx'] not in set(sel.tolist()):
            sel = np.concatenate([sel, [r['tidx']]])
    boards = r['pool'][sel]
    lin = r['lin'][sel].astype(np.float32)
    side = chess.WHITE if r['side'] == 'w' else chess.BLACK
    mem = om.memory_from(r['last'], r['seen'], r['ply'])
    idx, val, ptr = [], [], [0]
    for codes in boards:
        f = om.features(om.board_from(r['view'], codes, side), r['view'], mem, side, r['ply'])
        idx += [i for i, _ in f]
        val += [v for _, v in f]
        ptr.append(len(idx))
    tgt = int(np.where(sel == r['tidx'])[0][0]) if r['tidx'] >= 0 else -1
    return dict(idx=np.array(idx, np.int32), val=np.array(val, np.float32), ptr=np.array(ptr, np.int64),
                dense=dense_feats(r, sel, boards, lin), lin=lin, tgt=tgt, sel=sel)


def kings(boards: np.ndarray) -> int:
    ks = np.where(boards == chess.KING)
    return len(set(ks[1].tolist()))


def load_file(path: str) -> list[dict]:
    rng = np.random.default_rng(abs(hash(path)) % (2 ** 32))
    rows = pickle.load(open(path, 'rb'))
    kmax = int(os.environ.get('NN_POOL', '1000'))
    out = []
    for r in rows:
        if len(r['pool']) > kmax:   # pools stored at a larger size: use the linear top kmax
            r['pool'], r['lin'] = r['pool'][:kmax], r['lin'][:kmax]
            if r['tidx'] >= kmax:
                r['tidx'] = -1
        if len(r['pool']) < 2:
            continue
        sp = split_of(r)
        full = sp in ('test', 'team')
        if not full and r['tidx'] < 0:
            continue
        d = featurize_position(r, full, rng)
        d.update(split=sp, w=pos_weight(r), size=r['size'], tidx=r['tidx'], id=r['id'], ply=r['ply'],
                 side=r['side'], opp=r.get('opp', ''), elo=r['elo'], k=len(r['pool']),
                 kc_uni=kings(r['uni']) if r.get('uni') is not None else 0)
        if full:   # keep king codes for spread measurement
            d['kingsq'] = np.where(r['pool'] == chess.KING, np.arange(64)[None, :], -1).max(1).astype(np.int8)
        out.append(d)
    return out


_LIN_W = None


def lin_w() -> np.ndarray:
    global _LIN_W
    if _LIN_W is None:
        _LIN_W = np.asarray(om.OppModel.load().w, np.float32)
        _LIN_W[om.OFF_THREAT:om.OFF_DEV] = 0.0
    return _LIN_W


def load_uniform_file(path: str) -> list[dict]:
    """Pretraining rows from gen.py chunks (true board + 31 uniform boards from P), train split only.
    Dense context is rebuilt over the lineup (linear score from the deployed weights, rank, consensus)."""
    from scripts.opp_model.train_linear import load_chunk
    w = lin_w()
    out = []
    for r in load_chunk(path):
        if split_of(r) != 'train':
            continue
        boards = r['boards']
        side = chess.WHITE if r['side'] == 'w' else chess.BLACK
        mem = om.memory_from(r['last'], r['seen'], r['ply'])
        idx, val, ptr = [], [], [0]
        for codes in boards:
            f = om.features(om.board_from(r['view'], codes, side), r['view'], mem, side, r['ply'])
            idx += [i for i, _ in f]
            val += [v for _, v in f]
            ptr.append(len(idx))
        idx_a, val_a, ptr_a = np.array(idx, np.int32), np.array(val, np.float32), np.array(ptr, np.int64)
        lin = np.add.reduceat(w[idx_a] * val_a, ptr_a[:-1]) if len(idx_a) else np.zeros(len(boards), np.float32)
        lin = np.where(np.diff(ptr_a) > 0, lin, 0.0).astype(np.float32)
        order = np.argsort(-lin, kind='stable')
        rank = np.empty(len(lin), np.int64); rank[order] = np.arange(len(lin))
        pseudo = dict(pool=boards[order], lin=lin[order], size=r['size'])
        out.append(dict(idx=idx_a, val=val_a, ptr=ptr_a, dense=dense_feats(pseudo, rank, boards, lin), lin=lin,
                        tgt=0, w=pos_weight(r), split='pre'))
    return out


def load_cached(path: str, loader=None) -> list[dict]:
    cdir = os.environ.get('NN_CACHE', os.path.expanduser('~/work/featcache'))
    os.makedirs(cdir, exist_ok=True)
    tag = '' if loader is load_uniform_file else f".k{os.environ.get('NN_POOL', '1000')}"
    cache = os.path.join(cdir, path.strip('/').replace('/', '__') + tag + '.feat')
    loader = loader or load_file
    if os.path.exists(cache) and os.path.getmtime(cache) >= os.path.getmtime(path):
        return pickle.load(open(cache, 'rb'))
    out = loader(path)
    with open(cache + '.tmp', 'wb') as fh:
        pickle.dump(out, fh, protocol=4)
    os.replace(cache + '.tmp', cache)
    return out


def load_cached_uniform(path: str) -> list[dict]:
    return load_cached(path, load_uniform_file)


def build(files: list[str], workers: int = 4, uniform: bool = False) -> list[dict]:
    with ProcessPoolExecutor(workers) as ex:
        parts = list(ex.map(load_cached_uniform if uniform else load_cached, files))
    return [d for p in parts for d in p]


# ---------------------------------------------------------------------------------------------- model
def make_model(hidden=128, h2=None, dropout=0.0):
    h2 = h2 or max(16, hidden // 2)
    import torch
    import torch.nn as nn

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            hid = max(hidden, 1)
            self.emb = nn.EmbeddingBag(om.N_FEATURES, hid, mode='sum')
            nn.init.normal_(self.emb.weight, 0, 0.02)
            self.dense = nn.Linear(N_DENSE, hid)
            self.l2 = nn.Linear(hid, h2)
            self.out = nn.Linear(h2, 1)
            nn.init.zeros_(self.out.weight)
            nn.init.zeros_(self.out.bias)
            self.a = nn.Parameter(torch.ones(1))
            self.drop = nn.Dropout(dropout)

            self.lin_only = hidden == 0
            if self.lin_only:   # linear reranker on the same inputs (no hidden layer)
                self.emb = nn.EmbeddingBag(om.N_FEATURES, 1, mode='sum')
                nn.init.zeros_(self.emb.weight)
                self.dense = nn.Linear(N_DENSE, 1)
                nn.init.zeros_(self.dense.weight); nn.init.zeros_(self.dense.bias)

        def forward(self, idx, val, offsets, dense, lin):
            if self.lin_only:
                return self.a * lin + (self.emb(idx, offsets, per_sample_weights=val) + self.dense(dense)).squeeze(-1)
            h = self.emb(idx, offsets, per_sample_weights=val) + self.dense(dense)
            h = self.drop(torch.relu(h))
            h = torch.relu(self.l2(h))
            return self.a * lin + self.out(h).squeeze(-1)
    return Net()


def batch_tensors(ds: list[dict]):
    import torch
    idx, val, offs, dense, lin, seg = [], [], [], [], [], []
    base_nnz, base_b = 0, 0
    for j, d in enumerate(ds):
        idx.append(d['idx']); val.append(d['val'])
        offs.append(d['ptr'][:-1] + base_nnz)
        dense.append(d['dense']); lin.append(d['lin'])
        n = len(d['lin'])
        seg.append((base_b, n, d['tgt'], d.get('w', 1.0)))
        base_nnz += len(d['idx']); base_b += n
    t = lambda a, dt: torch.from_numpy(np.concatenate(a)).to(dt)  # noqa: E731
    return (t(idx, torch.long), t(val, torch.float32), t(offs, torch.long), t(dense, torch.float32),
            t(lin, torch.float32), seg)


def loss_of(model, ds):
    import torch
    idx, val, offs, dense, lin, seg = batch_tensors(ds)
    s = model(idx, val, offs, dense, lin)
    tot, wsum = 0.0, 0.0
    for b0, n, tgt, w in seg:
        x = s[b0:b0 + n]
        tot = tot + w * (torch.logsumexp(x, 0) - x[tgt])
        wsum += w
    return tot / wsum


def scores(model, d):
    import torch
    with torch.no_grad():
        idx, val, offs, dense, lin, _ = batch_tensors([d])
        return model(idx, val, offs, dense, lin).numpy()


def train(tr, va, epochs=12, lr=2e-3, wd=1e-5, bs=32, hidden=128, seed=0, log=print, evalevery=20, dropout=0.0,
          model=None):
    import torch
    torch.manual_seed(seed)
    model = model if model is not None else make_model(hidden, dropout=dropout)
    opt = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=wd)
    rng = np.random.default_rng(seed)
    def val_loss():
        model.eval()
        with torch.no_grad():
            return float(np.mean([float(loss_of(model, va[i:i + 64])) for i in range(0, len(va), 64)]))
    best = val_loss()
    best_state = {k: v.clone() for k, v in model.state_dict().items()}
    log(f'linear-only val loss {best:.4f}')
    for ep in range(epochs):
        model.train()
        order = rng.permutation(len(tr))
        t0 = time.time()
        for i in range(0, len(order), bs):
            loss = loss_of(model, [tr[j] for j in order[i:i + bs]])
            opt.zero_grad(); loss.backward(); opt.step()
            if (i // bs) % evalevery == evalevery - 1 or i + bs >= len(order):
                vl = val_loss()
                if vl < best:
                    best, best_state = vl, {k: v.clone() for k, v in model.state_dict().items()}
                model.train()
        log(f'epoch {ep} val loss {vl:.4f} best {best:.4f} a={float(model.a.detach()):.3f} ({time.time() - t0:.0f}s)')
    model.load_state_dict(best_state)
    return model, best


# --------------------------------------------------------------------------------------------- report
def evaluate(model, ev: list[dict]) -> dict:
    """Per test/team position: rank of the true board under linear and under the net, and king spread."""
    out = []
    for d in ev:
        s = scores(model, d) if model is not None else d['lin']
        order = np.argsort(-s, kind='stable')
        rank_nn = int(np.where(order == d['tgt'])[0][0]) if d['tgt'] >= 0 else 10 ** 9
        rank_lin = d['tidx'] if d['tidx'] >= 0 else 10 ** 9
        ks = d['kingsq']
        out.append(dict(split=d['split'], size=d['size'], k=d['k'], elo=d['elo'], rank_lin=rank_lin,
                        rank_nn=rank_nn,
                        kc_lin64=len(set(ks[:64].tolist()) - {-1}),
                        kc_nn64=len(set(ks[order[:64]].tolist()) - {-1}),
                        kc_lin32=len(set(ks[:32].tolist()) - {-1}),
                        kc_nn32=len(set(ks[order[:32]].tolist()) - {-1}), kc_uni32=d['kc_uni']))
    return out


BUCKETS = [(97, 1000), (1000, 10_000), (10_000, 100_000), (100_000, 400_000), (400_000, 10 ** 9)]


def report(rows: list[dict]) -> str:
    lines = []
    for name, filt in [('test games', lambda r: r['split'] == 'test'),
                       ('held-out teams', lambda r: r['split'] == 'team'),
                       ('test+team, |P| > 96', lambda r: r['size'] > 96)]:
        rs = [r for r in rows if filt(r)]
        if not rs:
            continue
        lines.append(f'\n## {name} (n={len(rs)} positions)')
        lines.append('| list size | n | true in pool | lin top32 | nn top32 | lin top64 | nn top64 | lin top96 | nn top96 |')
        lines.append('| --- | --- | --- | --- | --- | --- | --- | --- | --- |')
        for lo, hi in BUCKETS + [(97, 10 ** 9)]:
            b = [r for r in rs if lo <= r['size'] < hi]
            if not b:
                continue
            f = lambda key, K: np.mean([r[key] < K for r in b])  # noqa: E731
            lab = f'{lo:,}-{hi:,}' if hi < 10 ** 9 else (f'{lo:,}+' if lo > 97 else 'all >96')
            lines.append(f'| {lab} | {len(b)} | {f("rank_lin", 10**8):.3f} | {f("rank_lin", 32):.3f} | {f("rank_nn", 32):.3f} | '
                         f'{f("rank_lin", 64):.3f} | {f("rank_nn", 64):.3f} | {f("rank_lin", 96):.3f} | {f("rank_nn", 96):.3f} |')
        big = [r for r in rs if r['size'] > 4000]
        if big:
            m = lambda key: np.mean([r[key] for r in big])  # noqa: E731
            lines.append(f'\nEnemy-king squares covered, |P| > 4,000 (n={len(big)}): top32 lin {m("kc_lin32"):.2f} / '
                         f'nn {m("kc_nn32"):.2f} / uniform-32 {m("kc_uni32"):.2f}; top64 lin {m("kc_lin64"):.2f} / nn {m("kc_nn64"):.2f}')
    return '\n'.join(lines)


def main():
    import torch
    torch.set_num_threads(int(os.environ.get('NN_THREADS', '4')))
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    files = sorted(f for d in sys.argv[2:] for f in glob.glob(os.path.join(d, 'p*_*.pkl')))
    logf = open(out / 'train.log', 'a')

    def log(*a):
        s = ' '.join(str(x) for x in a)
        print(s, flush=True); logf.write(s + '\n'); logf.flush()

    t0 = time.time()
    data = build(files)
    tr = [d for d in data if d['split'] == 'train' and d['tgt'] >= 0]
    va = [d for d in data if d['split'] == 'val' and d['tgt'] >= 0]
    ev = [d for d in data if d['split'] in ('test', 'team')]
    log(f'{len(files)} files, positions train {len(tr)} val {len(va)} eval {len(ev)} '
        f'({time.time() - t0:.0f}s featurize)')
    cfg = dict(epochs=int(os.environ.get('NN_EPOCHS', '12')), hidden=int(os.environ.get('NN_HIDDEN', '128')),
               wd=float(os.environ.get('NN_WD', '1e-5')), lr=float(os.environ.get('NN_LR', '2e-3')),
               dropout=float(os.environ.get('NN_DROP', '0')))
    log('config', cfg)
    if os.environ.get('NN_EVAL_ONLY'):   # evaluate a saved model on these files (no training)
        st = json.load(open(os.environ['NN_EVAL_ONLY']))
        model = make_model(st['config']['hidden'])
        model.load_state_dict({k: torch.tensor(v) for k, v in st['state'].items()})
        model.eval()
        rows = evaluate(model, ev)
        log(report(rows))
        json.dump(rows, open(out / 'eval_rows.json', 'w'))
        return
    model = None
    pre = [d for d in os.environ.get('NN_PRETRAIN', '').split(',') if d]
    if pre:
        pfiles = sorted(f for d in pre for f in glob.glob(os.path.join(d, '**', 's*_*.pkl'), recursive=True))
        t1 = time.time()
        pdata = build(pfiles, uniform=True)
        log(f'pretrain: {len(pfiles)} files, {len(pdata)} positions ({time.time() - t1:.0f}s featurize)')
        pcfg = dict(cfg, epochs=int(os.environ.get('NN_PRE_EPOCHS', '3')), evalevery=200)
        model, _ = train(pdata, va, log=lambda *a: log('[pre]', *a), **pcfg)
        del pdata
        rows = evaluate(model, ev)
        log('[pre] eval after pretraining only:\n' + report(rows))
        cfg['lr'] = float(os.environ.get('NN_FT_LR', str(cfg['lr'] / 3)))
    model, vl = train(tr, va, log=log, model=model, **cfg)
    rows = evaluate(model, ev)
    rep = report(rows)
    log(rep)
    torch.save(model.state_dict(), out / 'nn_rerank.pt')
    sd = {k: v.numpy().tolist() for k, v in model.state_dict().items()}
    json.dump(dict(version=1, config=cfg, val_loss=vl, n_train=len(tr), state=sd), open(out / 'nn_rerank.json', 'w'))
    json.dump(rows, open(out / 'eval_rows.json', 'w'))


if __name__ == '__main__':
    main()

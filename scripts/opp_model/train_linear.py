"""Stage 1 linear model (ADR 0058): fit on raw replay data from gen.py, judge it against uniform sampling.

Usage: train_linear.py OUT_DIR DATA_DIR [DATA_DIR ...]   (dev only: NumPy + SciPy)

Objective: at each position, softmax over the true board and K boards drawn uniformly from Misty's
belief ("pick the true board out of the lineup"); positions weighted by the hidden side's rating.
Splits: games by hash of the id (test 15%, the same rule as gen.py stores wide samples for), validation
15% of the remaining games (for the L2 strength), and HOLDOUT_TEAMS removed from training entirely.

Main result (test games, positions with a 4,000-board uniform sample): the true board's estimated rank
in the whole list = (share of sampled boards scoring above it) x |P|, then
  in_top_1000 / in_top_96 : how often that rank is under 1,000 / 96  (uniform: 1000/|P|, 96/|P|)
  in_draw_96              : chance the true board is among 96 boards drawn by model weight
                            (uniform draw: 1 - (1 - 1/|P|)^96)
Writes OUT_DIR/opp_model.json (weights for bot/opp_model.py), OUT_DIR/eval.json, OUT_DIR/report.txt.
"""
from __future__ import annotations

import glob
import gzip
import hashlib
import json
import os
import pickle
import shutil
import tempfile
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import chess
import numpy as np
from scipy.optimize import minimize

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from bot import opp_model as om  # noqa: E402

HOLDOUT_TEAMS = ("Foggy Fischer", "Farsight", "Ex Republics")
LAMBDAS = (0.1, 0.3, 1.0, 3.0, 10.0, 30.0)   # 0.1 added Dec 8: with 1,182 games the fit chose 0.3, the grid edge


def game_hash(gid: str) -> int:
    return int(hashlib.sha256(gid.encode()).hexdigest(), 16) % 100


def split_of(r: dict) -> str:
    if r.get('opp') in HOLDOUT_TEAMS:
        return 'team'
    h = game_hash(r['id'])
    return 'test' if h < 15 else ('val' if h < 30 else 'train')


def pos_weight(r: dict) -> float:
    e = r['elo'] or 1500
    w = min(1.5, max(0.25, (e - 1300) / 400))
    return w * (1.5 if r['src'] == 'ours' else 1.0)


def sparse_rows(boards: np.ndarray, r: dict):
    """(idx int32, val float32, ptr int32) for the boards of one position."""
    side = chess.WHITE if r['side'] == 'w' else chess.BLACK
    mem = om.memory_from(r['last'], r['seen'], r['ply'])
    idx, val, ptr = [], [], [0]
    for codes in boards:
        f = om.features(om.board_from(r['view'], codes, side), r['view'], mem, side, r['ply'])
        idx += [i for i, _ in f]
        val += [v for _, v in f]
        ptr.append(len(idx))
    return np.array(idx, np.int32), np.array(val, np.float32), np.array(ptr, np.int32)


def load_chunk(path: str) -> list[dict]:
    """Rows of one gen.py chunk (.pkl, or .pkl.gz as shipped on the opp-model-data-dec8 branch)."""
    if path.endswith('.gz'):
        with gzip.open(path, 'rb') as fh:
            return pickle.load(fh)
    with open(path, 'rb') as fh:
        return pickle.load(fh)


def featurize_file(path: str) -> list[dict]:
    """Lineup features of every position. The 4,000-board ``wide`` samples are NOT featurized here
    (they were 95% of the memory); ``wide_summaries`` streams them at evaluation time."""
    out = []
    for i, r in enumerate(load_chunk(path)):
        f = sparse_rows(r['boards'], r)
        out.append(dict(id=r['id'], side=r['side'], ply=r['ply'], elo=r['elo'], opp=r.get('opp', ''),
                        src=r['src'], size=r['size'], hit=r['hit'], f=f, has_wide=r.get('wide') is not None,
                        file=path, pos=i))
    return out


def wide_summaries(job) -> dict:
    """For one chunk file and a list of weight vectors: per test/team position with a wide sample,
    (share of sampled boards above the true board counting ties half, model probability q of the
    true board over P) for each weight vector. Same estimator as before the streaming change."""
    path, weights = job
    out = {}
    for i, r in enumerate(load_chunk(path)):
        if r.get('wide') is None or split_of(r) not in ('test', 'team'):
            continue
        ti, tv, tp = sparse_rows(r['boards'][:1], r)
        wi, wv, wp = sparse_rows(r['wide'], r)
        eb = np.repeat(np.arange(len(wp) - 1), np.diff(wp))
        res = []
        for w in weights:
            st = float((w[ti] * tv).sum())
            s = np.bincount(eb, weights=w[wi] * wv, minlength=len(wp) - 1)
            n, size = len(s), r['size']
            frac = (np.sum(s > st) + 0.5 * np.sum(s == st)) / n
            mx = max(s.max(), st)
            q = np.exp(st - mx) / (size * np.mean(np.exp(s - mx)))
            res.append((float(frac), float(min(q, 1.0))))
        out[(path, i)] = res
    return out


class Data:
    """Flat sparse layout over positions; board 0 of each position is the true board."""

    def __init__(self, rows: list[dict], key: str = 'f'):
        idx, val, eb, bp, first, wts = [], [], [], [], [], []
        nb = 0
        for p, r in enumerate(rows):
            i, v, ptr = r[key]
            n = len(ptr) - 1
            idx.append(i.astype(np.int64))
            val.append(v.astype(np.float64))
            eb.append(nb + np.repeat(np.arange(n), np.diff(ptr)))
            bp.append(np.full(n, p))
            first.append(nb)
            wts.append(pos_weight(r))
            nb += n
        self.idx, self.val, self.eb = np.concatenate(idx), np.concatenate(val), np.concatenate(eb)
        self.bp, self.first, self.wt = np.concatenate(bp), np.array(first), np.array(wts)
        self.nb, self.npos = nb, len(rows)
        self.nboards = np.bincount(self.bp, minlength=self.npos)

    ARRAYS = ('idx', 'val', 'eb', 'bp', 'first', 'wt', 'nboards')

    def save(self, d: Path) -> None:
        """Write the arrays as .npy files, so worker processes can memory-map them instead of
        receiving a multi-GB pickle through a pipe (that fails on Windows)."""
        d.mkdir(parents=True, exist_ok=True)
        for k in self.ARRAYS:
            np.save(d / f'{k}.npy', getattr(self, k))
        (d / 'meta.json').write_text(json.dumps(dict(nb=int(self.nb), npos=int(self.npos))))

    @classmethod
    def load(cls, d: Path) -> 'Data':
        self = cls.__new__(cls)
        for k in cls.ARRAYS:
            setattr(self, k, np.load(d / f'{k}.npy', mmap_mode='r'))
        meta = json.loads((d / 'meta.json').read_text())
        self.nb, self.npos = meta['nb'], meta['npos']
        return self

    def logits(self, w):
        return np.bincount(self.eb, weights=w[self.idx] * self.val, minlength=self.nb)

    def _lse(self, s):
        mx = np.full(self.npos, -np.inf)
        np.maximum.at(mx, self.bp, s)
        z = np.bincount(self.bp, weights=np.exp(s - mx[self.bp]), minlength=self.npos)
        return mx, z

    def loss_grad(self, w, lam):
        s = self.logits(w)
        mx, z = self._lse(s)
        lp = s[self.first] - mx - np.log(z)
        coef = np.exp(s - mx[self.bp]) / z[self.bp] * self.wt[self.bp]
        coef[self.first] -= self.wt
        g = np.bincount(self.idx, weights=self.val * coef[self.eb], minlength=len(w))
        return -(self.wt * lp).sum() + 0.5 * lam * (w @ w), g + lam * w

    def lineup(self, w) -> dict:
        """Lineup-of-K metrics (unweighted means over positions)."""
        s = self.logits(w)
        mx, z = self._lse(s)
        lp = s[self.first] - mx - np.log(z)
        t = s[self.first]
        above = np.bincount(self.bp, weights=(s > t[self.bp]).astype(float), minlength=self.npos)
        ties = np.bincount(self.bp, weights=(s == t[self.bp]).astype(float), minlength=self.npos) - 1
        return dict(n=int(self.npos), gain_nats=float(np.mean(lp + np.log(self.nboards))),
                    top1=float(np.mean(above + ties == 0)), top1_uniform=float(np.mean(1 / self.nboards)),
                    rank_pct=float(np.mean((above + 0.5 * ties) / (self.nboards - 1))))


def wide_eval(rows: list[dict], summ: dict, k: int, label: str) -> dict:
    """Recall against the whole list, estimated from each position's 4,000-board uniform sample
    (``summ`` from ``wide_summaries``; ``k`` = which weight vector)."""
    rows = [r for r in rows if r['has_wide'] and (r['file'], r['pos']) in summ]
    if not rows:
        return dict(label=label, n=0)
    res = {k_: [] for k_ in ('top1000', 'top96', 'draw96', 'u1000', 'u96', 'udraw96', 'size')}
    for r in rows:
        frac, q = summ[(r['file'], r['pos'])][k]
        size = r['size']
        rank = frac * size
        res['top1000'].append(rank < 1000)
        res['top96'].append(rank < 96)
        res['draw96'].append(1 - (1 - q) ** 96)
        res['u1000'].append(min(1.0, 1000 / size))
        res['u96'].append(min(1.0, 96 / size))
        res['udraw96'].append(1 - (1 - 1 / size) ** 96)
        res['size'].append(size)
    out = dict(label=label, n=len(rows), median_size=float(np.median(res['size'])))
    for k_ in ('top1000', 'top96', 'draw96', 'u1000', 'u96', 'udraw96'):
        out[k_] = float(np.mean(res[k_]))
    big = np.array(res['size']) > 1000
    out['n_big'] = int(big.sum())
    for k_ in ('top1000', 'draw96', 'u1000', 'udraw96'):
        out[k_ + '_big'] = float(np.mean(np.array(res[k_])[big])) if big.any() else None
    return out


_FIT = {}


def _fit_init(tr_dir, va_dir):
    _FIT['tr'], _FIT['va'] = Data.load(Path(tr_dir)), Data.load(Path(va_dir))


def _fit_lambda(lam):
    res = minimize(_FIT['tr'].loss_grad, np.zeros(om.N_FEATURES), args=(lam,), jac=True, method='L-BFGS-B',
                   options=dict(maxiter=500))
    return lam, _FIT['va'].lineup(res.x), res.x, res.nit


def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    files = sorted(f for d in sys.argv[2:] for pat in ('*.pkl', '*.pkl.gz') for f in glob.glob(os.path.join(d, pat)))
    workers = int(os.environ.get('WORKERS', '4'))
    with ProcessPoolExecutor(workers) as ex:
        rows = [r for chunk in ex.map(featurize_file, files) for r in chunk]
    parts = {k: [r for r in rows if split_of(r) == k] for k in ('train', 'val', 'test', 'team')}
    lines = [f"{len(rows)} positions from {len({r['id'] for r in rows})} games; "
             + ', '.join(f"{k} {len(v)}" for k, v in parts.items())
             ]
    dtr, dva = Data(parts['train']), Data(parts['val'])
    best = None
    # The regularization grid is fitted in parallel (independent fits; LAMBDA_WORKERS, default WORKERS).
    tmp = Path(tempfile.mkdtemp(prefix='fow-lin-'))
    dtr.save(tmp / 'tr')
    dva.save(tmp / 'va')
    try:
        with ProcessPoolExecutor(min(len(LAMBDAS), int(os.environ.get('LAMBDA_WORKERS', workers))),
                                 initializer=_fit_init, initargs=(str(tmp / 'tr'), str(tmp / 'va'))) as ex:
            fits = list(ex.map(_fit_lambda, LAMBDAS))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for lam, m, x, nit in fits:
        lines.append(f"lambda {lam:5.1f}: val gain {m['gain_nats']:.4f} nats, rank {m['rank_pct']:.3f} ({nit} it)")
        if best is None or m['gain_nats'] > best[1]['gain_nats']:
            best = (lam, m, x)
    lam, _, w = best
    # refit on train + val with the chosen strength
    dall = Data(parts['train'] + parts['val'])
    w = minimize(dall.loss_grad, w, args=(lam,), jac=True, method='L-BFGS-B', options=dict(maxiter=500)).x
    ev = dict(lam=lam)
    for k in ('test', 'team'):
        if parts[k]:
            ev[k + '_lineup'] = Data(parts[k]).lineup(w)
            ev[k + '_lineup_uniform'] = Data(parts[k]).lineup(np.zeros_like(w))
    # Ablation: no threat inputs (everything else reduces to one 64 x 13 table per move, the cheapest
    # possible Rust scan). Same lambda; threat weights held at 0.
    keep = np.ones(om.N_FEATURES, bool)
    keep[om.OFF_THREAT:om.OFF_DEV] = False

    def masked(wv, lam_):
        f, g = dall.loss_grad(wv * keep, lam_)
        return f, g * keep
    w_table = minimize(masked, np.zeros(om.N_FEATURES), args=(lam,), jac=True, method='L-BFGS-B',
                       options=dict(maxiter=500)).x * keep
    # Optional: the same test-set metrics for earlier weight files (env COMPARE=path[,path...]), so a
    # retrain is judged against the previous model on identical positions.
    compare = [p for p in os.environ.get('COMPARE', '').split(',') if p]
    weights = [w, w_table] + [np.array(json.loads(Path(p).read_text())['w'], np.float64) for p in compare]
    wide_files = sorted({r['file'] for r in parts['test'] + parts['team'] if r['has_wide']})
    summ = {}
    with ProcessPoolExecutor(workers) as ex:
        for part in ex.map(wide_summaries, [(f, weights) for f in wide_files]):
            summ.update(part)
    test = parts['test']
    ev['wide'] = [wide_eval(test, summ, 0, 'test games'),
                  wide_eval([r for r in test if (r['elo'] or 0) >= 1800], summ, 0, 'test, hidden side 1800+'),
                  wide_eval([r for r in test if r['src'] == 'ours'], summ, 0, 'test, our games'),
                  wide_eval(parts['team'], summ, 0, 'held-out teams')]
    ev['wide_table_only'] = [wide_eval(test, summ, 1, 'test games (no threat inputs)'),
                             wide_eval(parts['team'], summ, 1, 'held-out teams (no threat)')]
    for j, p in enumerate(compare):
        tag = Path(p).parent.name
        ev.setdefault('compare', {})[p] = [wide_eval(test, summ, 2 + j, f'test games [{tag}]'),
                                           wide_eval(parts['team'], summ, 2 + j, f'held-out teams [{tag}]')]
    lines.append(f"chosen lambda {lam}")
    for k in ('test', 'team'):
        if k + '_lineup' in ev:
            m, u = ev[k + '_lineup'], ev[k + '_lineup_uniform']
            lines.append(f"{k} lineup of 32: top1 {m['top1']:.3f} (uniform {m['top1_uniform']:.3f}), "
                         f"rank {m['rank_pct']:.3f} (0.5), gain {m['gain_nats']:.3f} nats, n {m['n']}")
    lines.append("whole-list recall (estimated from 4,000-board samples):")
    lines.append(f"{'set':26s} {'n':>5s} {'med|P|':>8s} {'top1000':>8s} {'unif':>6s} {'top96':>6s} {'unif':>6s} "
                 f"{'draw96':>7s} {'unif':>6s}")
    for m in ev['wide'] + ev['wide_table_only'] + [m for v in ev.get('compare', {}).values() for m in v]:
        if m['n']:
            lines.append(f"{m['label']:26s} {m['n']:5d} {m['median_size']:8.0f} {m['top1000']:8.3f} {m['u1000']:6.3f} "
                         f"{m['top96']:6.3f} {m['u96']:6.3f} {m['draw96']:7.3f} {m['udraw96']:6.3f}")
            if m['n_big']:
                lines.append(f"{'  of which |P| > 1,000':26s} {m['n_big']:5d} {'':8s} {m['top1000_big']:8.3f} "
                             f"{m['u1000_big']:6.3f} {'':6s} {'':6s} {m['draw96_big']:7.3f} {m['udraw96_big']:6.3f}")
    text = '\n'.join(lines)
    print(text)
    (out / 'report.txt').write_text(text + '\n')
    (out / 'eval.json').write_text(json.dumps(ev, indent=1))
    (out / 'opp_model.json').write_text(json.dumps(dict(version=om.VERSION, lam=lam, holdout=HOLDOUT_TEAMS,
                                                        n_train=len(parts['train']) + len(parts['val']),
                                                        w=[round(float(x), 5) for x in w])))
    # The table-only fit (threat weights trained at 0): what the 'no threat inputs' rows measure, and
    # the consistent thing to deploy, rather than zeroing the threat part of the full fit.
    (out / 'opp_model_table.json').write_text(json.dumps(dict(version=om.VERSION, lam=lam, holdout=HOLDOUT_TEAMS,
                                                              n_train=len(parts['train']) + len(parts['val']),
                                                              table_only=True,
                                                              w=[round(float(x), 5) for x in w_table])))


if __name__ == '__main__':
    main()

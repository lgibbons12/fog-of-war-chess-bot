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
import hashlib
import json
import os
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import chess
import numpy as np
from scipy.optimize import minimize

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from bot import opp_model as om  # noqa: E402

HOLDOUT_TEAMS = ("Foggy Fischer", "Farsight", "Ex Republics")
LAMBDAS = (0.3, 1.0, 3.0, 10.0, 30.0)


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


def featurize_file(path: str) -> list[dict]:
    out = []
    for r in pickle.load(open(path, 'rb')):
        f = sparse_rows(r['boards'], r)
        wide = sparse_rows(r['wide'], r) if r.get('wide') is not None else None
        out.append(dict(id=r['id'], side=r['side'], ply=r['ply'], elo=r['elo'], opp=r.get('opp', ''),
                        src=r['src'], size=r['size'], hit=r['hit'], f=f, wide=wide))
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


def wide_eval(rows: list[dict], w: np.ndarray, label: str) -> dict:
    """Recall against the whole list, estimated from each position's 4,000-board uniform sample."""
    rows = [r for r in rows if r['wide'] is not None]
    if not rows:
        return dict(label=label, n=0)
    true_rows = [dict(r, f=r['f']) for r in rows]
    dt = Data(true_rows)
    st = dt.logits(w)[dt.first]
    dw = Data(rows, key='wide')
    sw = dw.logits(w)
    res = {k: [] for k in ('top1000', 'top96', 'draw96', 'u1000', 'u96', 'udraw96', 'size')}
    for p, r in enumerate(rows):
        s = sw[dw.bp == p]
        n, size = len(s), r['size']
        frac = (np.sum(s > st[p]) + 0.5 * np.sum(s == st[p])) / n
        rank = frac * size
        mx = max(s.max(), st[p])
        q = np.exp(st[p] - mx) / (size * np.mean(np.exp(s - mx)))
        res['top1000'].append(rank < 1000)
        res['top96'].append(rank < 96)
        res['draw96'].append(1 - (1 - min(q, 1.0)) ** 96)
        res['u1000'].append(min(1.0, 1000 / size))
        res['u96'].append(min(1.0, 96 / size))
        res['udraw96'].append(1 - (1 - 1 / size) ** 96)
        res['size'].append(size)
    out = dict(label=label, n=len(rows), median_size=float(np.median(res['size'])))
    for k in ('top1000', 'top96', 'draw96', 'u1000', 'u96', 'udraw96'):
        out[k] = float(np.mean(res[k]))
    big = np.array(res['size']) > 1000
    out['n_big'] = int(big.sum())
    for k in ('top1000', 'draw96', 'u1000', 'udraw96'):
        out[k + '_big'] = float(np.mean(np.array(res[k])[big])) if big.any() else None
    return out


def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    files = sorted(f for d in sys.argv[2:] for f in glob.glob(os.path.join(d, '*.pkl')))
    with ProcessPoolExecutor(int(os.environ.get('WORKERS', '4'))) as ex:
        rows = [r for chunk in ex.map(featurize_file, files) for r in chunk]
    parts = {k: [r for r in rows if split_of(r) == k] for k in ('train', 'val', 'test', 'team')}
    lines = [f"{len(rows)} positions from {len({r['id'] for r in rows})} games; "
             + ', '.join(f"{k} {len(v)}" for k, v in parts.items())
             ]
    dtr, dva = Data(parts['train']), Data(parts['val'])
    best = None
    for lam in LAMBDAS:
        res = minimize(dtr.loss_grad, np.zeros(om.N_FEATURES), args=(lam,), jac=True, method='L-BFGS-B',
                       options=dict(maxiter=500))
        m = dva.lineup(res.x)
        lines.append(f"lambda {lam:5.1f}: val gain {m['gain_nats']:.4f} nats, rank {m['rank_pct']:.3f} ({res.nit} it)")
        if best is None or m['gain_nats'] > best[1]['gain_nats']:
            best = (lam, m, res.x)
    lam, _, w = best
    # refit on train + val with the chosen strength
    dall = Data(parts['train'] + parts['val'])
    w = minimize(dall.loss_grad, w, args=(lam,), jac=True, method='L-BFGS-B', options=dict(maxiter=500)).x
    ev = dict(lam=lam)
    for k in ('test', 'team'):
        if parts[k]:
            ev[k + '_lineup'] = Data(parts[k]).lineup(w)
            ev[k + '_lineup_uniform'] = Data(parts[k]).lineup(np.zeros_like(w))
    ev['wide'] = [wide_eval(parts['test'], w, 'test games'),
                  wide_eval([r for r in parts['test'] if (r['elo'] or 0) >= 1800], w, 'test, hidden side 1800+'),
                  wide_eval([r for r in parts['test'] if r['src'] == 'ours'], w, 'test, our games'),
                  wide_eval(parts['team'], w, 'held-out teams')]
    # Ablation: no threat inputs (everything else reduces to one 64 x 13 table per move, the cheapest
    # possible Rust scan). Same lambda; threat weights held at 0.
    keep = np.ones(om.N_FEATURES, bool)
    keep[om.OFF_THREAT:om.OFF_DEV] = False

    def masked(wv, lam_):
        f, g = dall.loss_grad(wv * keep, lam_)
        return f, g * keep
    w_table = minimize(masked, np.zeros(om.N_FEATURES), args=(lam,), jac=True, method='L-BFGS-B',
                       options=dict(maxiter=500)).x * keep
    ev['wide_table_only'] = [wide_eval(parts['test'], w_table, 'test games (no threat inputs)'),
                             wide_eval(parts['team'], w_table, 'held-out teams (no threat)')]
    lines.append(f"chosen lambda {lam}")
    for k in ('test', 'team'):
        if k + '_lineup' in ev:
            m, u = ev[k + '_lineup'], ev[k + '_lineup_uniform']
            lines.append(f"{k} lineup of 32: top1 {m['top1']:.3f} (uniform {m['top1_uniform']:.3f}), "
                         f"rank {m['rank_pct']:.3f} (0.5), gain {m['gain_nats']:.3f} nats, n {m['n']}")
    lines.append("whole-list recall (estimated from 4,000-board samples):")
    lines.append(f"{'set':26s} {'n':>5s} {'med|P|':>8s} {'top1000':>8s} {'unif':>6s} {'top96':>6s} {'unif':>6s} "
                 f"{'draw96':>7s} {'unif':>6s}")
    for m in ev['wide'] + ev['wide_table_only']:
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


if __name__ == '__main__':
    main()

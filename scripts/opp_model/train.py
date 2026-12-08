"""Fit and evaluate the opponent-position model (ADR 0058). Dev-only (NumPy + SciPy).

Conditional logit: at each replayed position, P(true board | boards) = softmax(w . phi) over the true
board and K boards drawn uniformly from P. Uniform-P baseline = log(1/(K+1)). Positions weighted by the
predicted side's Elo. Games are split train/test by a hash of the game id (test = 15%).

Usage: train.py OUT_DIR data0.pkl [data1.pkl ...]
Writes OUT_DIR/opp_model.json (weights for bot/opp_model.py) and OUT_DIR/eval.json, prints a table.
"""
from __future__ import annotations

import hashlib
import json
import pickle
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from bot import opp_model as om  # noqa: E402

LAMBDA = 3.0   # L2 strength (sum over weighted positions ~ tens of thousands)


def is_test(gid: str) -> bool:
    return int(hashlib.sha256(gid.encode()).hexdigest(), 16) % 100 < 15


def pos_weight(r: dict) -> float:
    e = r['elo'] or 1500
    w = min(1.5, max(0.25, (e - 1300) / 400))
    return w * (1.5 if r['src'] == 'ours' else 1.0)


class Data:
    """Flat sparse layout: entry -> board (eb), board -> position (bp), true board = first of each pos."""

    def __init__(self, rows: list[dict], mask=None):
        idx, val, eb, bp, first, wts = [], [], [], [], [], []
        nb = 0
        for p, r in enumerate(rows):
            i, v, ptr = r['f']
            nboards = len(ptr) - 1
            idx.append(i.astype(np.int64))
            val.append(v)
            eb.append(nb + np.repeat(np.arange(nboards), np.diff(ptr)))
            bp.append(np.full(nboards, p))
            first.append(nb)
            wts.append(pos_weight(r))
            nb += nboards
        self.idx = np.concatenate(idx)
        self.val = np.concatenate(val).astype(np.float64)
        if mask is not None:
            keep = mask[self.idx]
            self.idx, self.val, eb_all = self.idx[keep], self.val[keep], np.concatenate(eb)[keep]
        else:
            eb_all = np.concatenate(eb)
        self.eb = eb_all
        self.bp = np.concatenate(bp)
        self.first = np.array(first)
        self.wt = np.array(wts)
        self.nb, self.npos = nb, len(rows)
        self.nboards = np.bincount(self.bp, minlength=self.npos)

    def logits(self, w: np.ndarray) -> np.ndarray:
        return np.bincount(self.eb, weights=w[self.idx] * self.val, minlength=self.nb)

    def logp_true(self, s: np.ndarray) -> np.ndarray:
        mx = np.full(self.npos, -np.inf)
        np.maximum.at(mx, self.bp, s)
        z = np.bincount(self.bp, weights=np.exp(s - mx[self.bp]), minlength=self.npos)
        return s[self.first] - mx - np.log(z), mx, z

    def loss_grad(self, w: np.ndarray):
        s = self.logits(w)
        lp, mx, z = self.logp_true(s)
        p = np.exp(s - mx[self.bp]) / z[self.bp]
        coef = p * self.wt[self.bp]
        coef[self.first] -= self.wt
        g = np.bincount(self.idx, weights=self.val * coef[self.eb], minlength=len(w))
        loss = -(self.wt * lp).sum() + 0.5 * LAMBDA * (w @ w)
        return loss, g + LAMBDA * w

    def metrics(self, s: np.ndarray) -> dict:
        lp, _, _ = self.logp_true(s)
        base = -np.log(self.nboards)
        t = s[self.first]
        above = np.bincount(self.bp, weights=(s > t[self.bp]).astype(float), minlength=self.npos)
        ties = np.bincount(self.bp, weights=(s == t[self.bp]).astype(float), minlength=self.npos) - 1
        pct = (above + 0.5 * ties) / (self.nboards - 1)        # 0 = true ranked first, 0.5 = chance
        return dict(n=int(self.npos), gain_nats=float(np.mean(lp - base)),
                    top1=float(np.mean(above + ties == 0)), top1_uniform=float(np.mean(1 / self.nboards)),
                    rank_pct=float(np.mean(pct)), top_quarter=float(np.mean(pct < 0.25)))


def fit(d: Data, n: int) -> np.ndarray:
    res = minimize(d.loss_grad, np.zeros(n), jac=True, method='L-BFGS-B', options=dict(maxiter=400))
    print('  fit:', res.message, 'iters', res.nit, file=sys.stderr)
    return res.x


def threat_calibration(d: Data, s: np.ndarray, rows) -> dict:
    """At positions where some but not all boards have a hidden check on our king: mean predicted
    probability of a hidden check (uniform vs model) and how often the true board had one."""
    chk = np.zeros(d.nb)
    sel = d.idx == om.OFF_THREAT + 0
    sel |= d.idx == om.OFF_THREAT + om.N_THREAT
    sel |= d.idx == om.OFF_THREAT + 2 * om.N_THREAT
    chk[d.eb[sel]] = 1.0
    frac = np.bincount(d.bp, weights=chk, minlength=d.npos) / d.nboards
    mixed = (frac > 0) & (frac < 1)
    mx = np.full(d.npos, -np.inf)
    np.maximum.at(mx, d.bp, s)
    e = np.exp(s - mx[d.bp])
    pm = np.bincount(d.bp, weights=e * chk, minlength=d.npos) / np.bincount(d.bp, weights=e, minlength=d.npos)
    return dict(n=int(mixed.sum()), truth=float(chk[d.first][mixed].mean()),
                uniform=float(frac[mixed].mean()), model=float(pm[mixed].mean()))


def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for p in sys.argv[2:]:
        rows += pickle.load(open(p, 'rb'))
    train = [r for r in rows if not is_test(r['id'])]
    test = [r for r in rows if is_test(r['id'])]
    print(f'{len(rows)} positions; train {len(train)} test {len(test)}; '
          f'test games {len({r["id"] for r in test})}; true board drawn in sample {np.mean([r["hit"] for r in rows]):.3f}')
    n = om.N_FEATURES
    groups = {
        'pst': (om.OFF_PST, om.OFF_STATUS),
        'memory': (om.OFF_STATUS, om.OFF_THREAT),
        'threat': (om.OFF_THREAT, om.OFF_DEV),
    }
    results = {}
    variants = {'pst only': ['pst'], 'memory only': ['memory'], 'threat only': ['threat'], 'full': None}
    w_full = None
    test_all = Data(test)
    for name, gs in variants.items():
        mask = None
        if gs is not None:
            mask = np.zeros(n, bool)
            for gname in gs:
                a, b = groups[gname]
                mask[a:b] = True
        dtr = Data(train, mask)
        w = fit(dtr, n)
        if mask is not None:
            w[~mask] = 0.0
        results[name] = dict(train=dtr.metrics(dtr.logits(w)), test=test_all.metrics(test_all.logits(w)))
        if gs is None:
            w_full = w
    # tilt baseline (ADR 0056): zone hits + 0.5 x attacked pieces, tilt 1.0
    wt = np.zeros(n)
    for ph in range(om.N_PHASE):
        o = om.OFF_THREAT + ph * om.N_THREAT
        wt[o + 2] = 1.0
        wt[o + 3:o + 7] = 0.5
    results['tilt 1.0'] = dict(test=test_all.metrics(test_all.logits(wt)))
    results['uniform'] = dict(test=test_all.metrics(np.zeros(test_all.nb)))
    # by source / strength on test
    s = test_all.logits(w_full)
    by = {}
    for label, f in (('ours', lambda r: r['src'] == 'ours'), ('opp>=1800', lambda r: r['elo'] >= 1800),
                     ('ply<20', lambda r: r['ply'] < 20), ('ply>=50', lambda r: r['ply'] >= 50)):
        sub = [r for r in test if f(r)]
        if sub:
            d = Data(sub)
            by[label] = dict(full=d.metrics(d.logits(w_full)), uniform=d.metrics(np.zeros(d.nb)))
    results['by_subset'] = by
    results['check_calibration'] = dict(full=threat_calibration(test_all, s, test),
                                        tilt=threat_calibration(test_all, test_all.logits(wt), test))
    (out / 'eval.json').write_text(json.dumps(results, indent=1))
    (out / 'opp_model.json').write_text(json.dumps(dict(version=om.VERSION, lam=LAMBDA,
                                                        n_train=len(train), w=[round(float(x), 5) for x in w_full])))
    print(f'{"model":14s} {"gain nats":>9s} {"top1":>6s} {"rank%":>6s} {"topQ":>6s}')
    for name, r in results.items():
        if 'test' in r:
            m = r['test']
            print(f'{name:14s} {m["gain_nats"]:9.3f} {m["top1"]:6.3f} {m["rank_pct"]:6.3f} {m["top_quarter"]:6.3f}')
    print('top1 under uniform', results['uniform']['test']['top1_uniform'])
    print(json.dumps(by, indent=0))
    print('check calibration', results['check_calibration'])


if __name__ == '__main__':
    main()

"""Features of every legal move for the learned move scorer (ADR 0071). Shared by training
(scripts/opp_model/train_moves.py) and the bot (bot/agents/misty_sf_agent.py, ``move_scorer``).

Input: a dict ``r`` in the gen_moves.py layout (per-board values V [boards, moves], raw cp R, linear
scores lin, model-top mask top, pool_lse / pool_min / pool_k, |P| size, king/hang counts, moved and
captured piece types, ply). NumPy only.
"""
from __future__ import annotations

import math

import numpy as np

VAL = {0: 0, 1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}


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



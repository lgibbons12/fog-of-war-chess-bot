"""Re-rank ADR 0070 move-weighting variants on the overnight gen_moves data (31.5k positions, v16 pipeline).
Each variant is a key computed from the per-move features; the soft king veto of v16
(x (1 - 4 x king share on uniform 512 + model top 2,000)) is applied to every variant.
Regret = true-board Stockfish (20k nodes) of the best legal move minus that of the picked move, in cp.
CI = 95% bootstrap over games, difference vs v16.
Usage: rerank.py DATA_DIR [OUT.txt]"""
import glob, os, pickle, sys
from multiprocessing import Pool
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from scripts.opp_model import train_moves as tm
from bot.move_features import FEATS

F = {k: i for i, k in enumerate(FEATS)}


def one(f):
    out = []
    try:
        rows = pickle.load(open(f, 'rb'))
    except Exception:
        return out
    for r in rows:
        y = tm.labels(r); ok = ~np.isnan(y)
        if ok.sum() < 2:
            continue
        X, hand, handA = tm.featurize(r)
        nu = max(r['nu'], 1)
        kshare = (np.asarray(r['ku']) + np.asarray(r['kk'])) / (nu + 2000)
        out.append(dict(X=X, y=y, ok=ok, id=r['id'], split=tm.split_of(r), size=r['size'], kshare=kshare))
    return out


def col(d, k):
    return d['X'][:, F[k]].astype(np.float64)


def hang(d, w, src='hu'):
    return w * col(d, 'hang_net_u') * 9 if src == 'hu' else w * col(d, 'hk') * col(d, 'netloss') * 9


V = {
    'v16: 0.7 mean / 0.3 worst 3': lambda d: d['hand'],
    'mean only': lambda d: col(d, 'mean'),
    'wm 0.5 worst 3': lambda d: .5 * col(d, 'mean') + .5 * col(d, 'w3'),
    'wm 0.7 worst 10': lambda d: .7 * col(d, 'mean') + .3 * col(d, 'w10'),
    'wm 0.5 worst 10': lambda d: .5 * col(d, 'mean') + .5 * col(d, 'w10'),
    'wm 0.3 worst 10': lambda d: .3 * col(d, 'mean') + .7 * col(d, 'w10'),
    'v16 + hang 0.05': lambda d: d['hand'] - hang(d, .05),
    'A: wm 0.5 worst 10 + hang 0.05': lambda d: .5 * col(d, 'mean') + .5 * col(d, 'w10') - hang(d, .05),
    'A + hang 0.10': lambda d: .5 * col(d, 'mean') + .5 * col(d, 'w10') - hang(d, .10),
    'prob-wt mean only': lambda d: col(d, 'pmean'),
    'prob-wt 0.7 / CVaR10': lambda d: .7 * col(d, 'pmean') + .3 * col(d, 'pcvar10'),
    'prob-wt 0.5 / CVaR10': lambda d: .5 * col(d, 'pmean') + .5 * col(d, 'pcvar10'),
    'prob-wt 0.5 / CVaR25': lambda d: .5 * col(d, 'pmean') + .5 * col(d, 'pcvar25'),
    'B: prob-wt 0.5 / CVaR10 + hang 0.05': lambda d: .5 * col(d, 'pmean') + .5 * col(d, 'pcvar10') - hang(d, .05),
    'B + hang 0.10': lambda d: .5 * col(d, 'pmean') + .5 * col(d, 'pcvar10') - hang(d, .10),
    'mix: 0.25 mean+0.25 pmean+0.5 CVaR10 + hang': lambda d: .25 * col(d, 'mean') + .25 * col(d, 'pmean') + .5 * col(d, 'pcvar10') - hang(d, .05),
}


def key(d, fn, veto=True):
    k = np.asarray(fn(d), np.float64)
    if veto:
        k = k * np.clip(1 - 4 * d['kshare'], 0, 1)
    return k


def stats(pos, keys):
    reg = []; big = kc = 0
    for d, s in zip(pos, keys):
        s = np.where(d['ok'], s, -np.inf); j = int(np.argmax(s)); best = np.nanmax(d['y'])
        reg.append(best - d['y'][j]); big += reg[-1] > 200; kc += d['y'][j] <= -tm.CAP
    return np.array(reg), big / len(pos), kc / len(pos)


def main():
    files = sorted(glob.glob(os.path.join(sys.argv[1], '**', '*.pkl'), recursive=True))
    with Pool(4) as p:
        pos = [d for chunk in p.map(one, files, chunksize=4) for d in chunk]
    for d in pos:
        d['hand'] = d['X'][:, F['hand']].astype(np.float64)
    games = sorted({d['id'] for d in pos}); gi = {g: i for i, g in enumerate(games)}
    G = np.array([gi[d['id']] for d in pos])
    rng = np.random.default_rng(0); B = [rng.integers(0, len(games), len(games)) for _ in range(1000)]
    cnt = [np.bincount(b, minlength=len(games)) for b in B]
    lines = [f'positions {len(pos)}, games {len(games)}; soft king veto applied to all; regret in cp (true board, SF 20k nodes)', '']
    for veto in (True, False):
        base, _, _ = stats(pos, [key(d, V['v16: 0.7 mean / 0.3 worst 3'], veto) for d in pos])
        lines.append(f"{'variant':46s} {'regret':>7s} {'>200cp':>7s} {'kingcap':>7s} {'vs v16 [95% CI]':>24s}  better/worse  (veto={'on' if veto else 'off'})")
        for name, fn in V.items():
            reg, big, kc = stats(pos, [key(d, fn, veto) for d in pos])
            diff = reg - base
            gs = np.bincount(G, weights=diff, minlength=len(games)); gn = np.bincount(G, minlength=len(games))
            bs = [(c * gs).sum() / (c * gn).sum() for c in cnt]
            lo, hi = np.percentile(bs, [2.5, 97.5])
            lines.append(f'{name:46s} {reg.mean():7.1f} {big:7.1%} {kc:7.2%} {diff.mean():+8.1f} [{lo:+6.1f},{hi:+6.1f}]   {int((diff<0).sum()):5d}/{int((diff>0).sum()):d}')
        lines.append('')
    # by belief size
    lines.append('by |P| band (veto on): v16 / A / B regret')
    for lo_, hi_ in [(0, 100), (100, 10_000), (10_000, 10**9)]:
        P = [d for d in pos if lo_ <= d['size'] < hi_]
        r = [stats(P, [key(d, V[n]) for d in P])[0].mean() for n in ('v16: 0.7 mean / 0.3 worst 3', 'A: wm 0.5 worst 10 + hang 0.05', 'B: prob-wt 0.5 / CVaR10 + hang 0.05')]
        lines.append(f'  |P| {lo_}-{hi_}: n={len(P)}  ' + ' / '.join(f'{x:.1f}' for x in r))
    txt = '\n'.join(lines); print(txt)
    if len(sys.argv) > 2:
        open(sys.argv[2], 'w').write(txt + '\n')


if __name__ == '__main__':
    main()

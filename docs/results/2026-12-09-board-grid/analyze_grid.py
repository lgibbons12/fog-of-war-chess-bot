"""Board count x scoring rule (ADR 0072). Usage: analyze_grid.py OUT_DIR [report.txt] [csv]

Reads gen_grid.py chunks. For every position and board count N, builds the board set v16 would score at
that N (model top t + u uniform draws, deduplicated; every board of P when |P| <= N) as a gen_moves-style
dict, runs bot/move_features.featurize on it, and picks a move with each rule. Rules and the soft king
veto are defined exactly as in the 31k re-rank (thread "Train a net to choose moves", rerank.py; ADR
0070/0071): veto key * clip(1 - 4 (ku + kk) / (nu + 2000), 0, 1) on every rule; LightGBM scores are
min-max scaled per position first (as bot `_ms_keys`).
Regret = best true-board cp (SF 20k nodes, clipped +-1500) minus the picked move's. CIs: 95% game bootstrap.
"""
import collections
import glob
import os
import pickle
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
from bot.move_features import FEATS, featurize  # noqa: E402
from bot.move_scorer import TreeScorer  # noqa: E402

CAP = 1500.0
F = {k: i for i, k in enumerate(FEATS)}
SIZES = {96: (64, 32), 192: (160, 32), 384: (320, 64), 640: (512, 128)}
SCORER = TreeScorer.load(os.environ.get('GRID_SCORER'))
EXTRA_SCORERS = {}   # name -> (TreeScorer, set of N it was trained for or None)


def subset(r, N):
    nb = len(r['lin'])
    mr, ur = np.asarray(r['mrank']), np.asarray(r['urank'])
    if r['size'] <= N:
        idx = np.arange(nb)   # gen_grid stores every board of P when |P| <= 640
        top = np.zeros(len(idx), bool)
    else:
        t, u = SIZES[N]
        m_idx = [i for i in np.argsort(mr) if 0 <= mr[i] < t]
        have = set(m_idx)
        u_idx = [i for i in np.argsort(ur) if ur[i] >= 0 and i not in have][:u]
        idx = np.array(m_idx + u_idx)
        top = np.arange(len(idx)) < len(m_idx)
    d = {k: r[k] for k in ('pool_lse', 'pool_min', 'pool_k', 'size', 'ply', 'nu', 'ku', 'hu', 'kk', 'hk',
                           'k200', 'h200', 'piece', 'took')}
    d.update(V=np.asarray(r['V'], np.float64)[idx], R=np.asarray(r['R'])[idx], lin=np.asarray(r['lin'])[idx],
             top=top)
    return d, idx


def worst_scaled(V, n):
    """0.5 mean + 0.5 mean of the worst round(n * 10 / 96) boards (A with a tail that scales with N)."""
    out = np.full(V.shape[1], -9.0)
    k = max(1, round(n * 10 / 96))
    for j in range(V.shape[1]):
        v = V[:, j][~np.isnan(V[:, j])]
        if len(v):
            s = np.sort(v)
            out[j] = 0.5 * v.mean() + 0.5 * s[:k].mean()
    return out


def rules(d, X, size, n):
    c = lambda k: X[:, F[k]].astype(np.float64)
    hang = .05 * c('hang_net_u') * 9
    A = .5 * c('mean') + .5 * c('w10') - hang
    B = .5 * c('pmean') + .5 * c('pcvar10') - hang
    out = {
        'v16 (0.7 mean / 0.3 worst n/32)': c('hand'),
        'A (0.5 mean / 0.5 worst 10 + hang)': A,
        'A-scaled (worst 10% of boards + hang)': worst_scaled(d['V'], n) - hang,
        'B (prob-wt 0.5 / CVaR10 + hang)': B,
        'Blend (.25 mean+.25 pmean+.5 CVaR10 + hang)': .25 * c('mean') + .25 * c('pmean') + .5 * c('pcvar10') - hang,
        'Size switch (B if |P|<1000 else A)': B if size < 1000 else A,
    }
    for name, sc in [('LightGBM (96-board model)', SCORER)] + [(k, v) for k, v in EXTRA_SCORERS.items()]:
        if sc is not None:
            s = sc.predict(X)
            lo, hi = s.min(), s.max()
            out[name] = (s - lo) / (hi - lo if hi > lo else 1.0)
    return out


def load(out_dir):
    pos = []
    for f in sorted(glob.glob(os.path.join(out_dir, '**', '*.pkl'), recursive=True)):
        try:
            rows = pickle.load(open(f, 'rb'))
        except Exception as e:
            print('bad chunk', f, e, file=sys.stderr); continue
        for r in rows:
            y = np.clip(np.array([np.nan if x is None else x for x in r['true']], np.float64), -CAP, CAP)
            ok = ~np.isnan(y)
            if ok.sum() < 2:
                continue
            kshare = (np.asarray(r['ku']) + np.asarray(r['kk'])) / (max(r['nu'], 1) + 2000)
            veto = np.clip(1 - 4 * kshare, 0, 1)
            e = dict(id=r['id'], side=r['side'], gply=r['gply'], size=r['size'], kind=r.get('kind', 'S'),
                     played=r['played'], moves=r['moves'], y=y, ok=ok, turning=r.get('turning') or [],
                     split=r.get('split', ''), true_in={}, picks={}, regret={}, secs={})
            for N in SIZES:
                s = subset(r, N)
                if s is None:
                    continue
                d, idx = s
                X, _, _ = featurize(d)
                e['true_in'][N] = bool(np.asarray(r['is_true'])[idx].any())
                e['secs'][N] = float(np.asarray(r['tb'])[idx].sum() + r.get('t_sel', 0.0))
                best = np.nanmax(y)
                for name, k in rules(d, X, r['size'], len(idx)).items():
                    k = np.where(ok, k * veto, -np.inf)
                    j = int(np.argmax(k))
                    e['picks'][(name, N)] = r['moves'][j]
                    e['regret'][(name, N)] = best - y[j]
            pos.append(e)
    return pos


def boot(pos, key, base, rng_seed=0, nb=1000):
    """Mean of regret[key] - regret[base] with a 95% game-bootstrap CI (positions missing either skipped)."""
    pairs = [(p['id'], p['regret'][key] - p['regret'][base]) for p in pos if key in p['regret'] and base in p['regret']]
    if not pairs:
        return np.nan, np.nan, np.nan
    games = sorted({g for g, _ in pairs}); gi = {g: i for i, g in enumerate(games)}
    G = np.array([gi[g] for g, _ in pairs]); D = np.array([x for _, x in pairs])
    gs = np.bincount(G, D, len(games)); gn = np.bincount(G, minlength=len(games))
    rng = np.random.default_rng(rng_seed)
    bs = []
    for _ in range(nb):
        c = np.bincount(rng.integers(0, len(games), len(games)), minlength=len(games))
        bs.append((c * gs).sum() / max((c * gn).sum(), 1))
    return D.mean(), np.percentile(bs, 2.5), np.percentile(bs, 97.5)


BANDS = [(1, 96), (97, 640), (641, 10_000), (10_001, 100_000), (100_001, 10 ** 12)]


def report(pos, names):
    L = []
    base = ('v16 (0.7 mean / 0.3 worst n/32)', 96)
    S = [p for p in pos if p['kind'] == 'S']
    Lp = [p for p in pos if p['kind'] == 'L']
    L.append(f'positions: {len(S)} sampled held-out (test + team games of ADR 0071), {len(Lp)} from v16\'s arena losses')
    L.append('regret = best true-board move minus pick, cp (SF 20k nodes, +-1500 cap); >200 = share of picks losing >200 cp')
    L.append('diff = vs v16 rule at 96 boards (today\'s bot), 95% game-bootstrap CI; negative = better\n')
    for title, P in [('SAMPLED HELD-OUT POSITIONS', S), ('v16 ARENA-LOSS POSITIONS (every own move)', Lp)]:
        if not P:
            continue
        L.append(f'== {title}: n={len(P)}, games={len({p["id"] for p in P})} ==')
        L.append(f'{"rule":46s} ' + ' '.join(f'{f"N={N} regret  >200  diff [CI]":>36s}' for N in SIZES))
        for name in names:
            cells = []
            for N in SIZES:
                key = (name, N)
                r = np.array([p['regret'][key] for p in P if key in p['regret']])
                if not len(r):
                    cells.append(f'{"-":>36s}'); continue
                m, lo, hi = boot(P, key, base)
                cells.append(f'{r.mean():7.1f} {np.mean(r > 200):5.1%} {m:+6.1f} [{lo:+5.1f},{hi:+5.1f}]')
            L.append(f'{name:46s} ' + ' '.join(cells))
        L.append('')
    # by belief size, sampled
    L.append('== SAMPLED, mean regret by |P| band (rows: rule, cols: N) ==')
    for lo_, hi_ in BANDS:
        P = [p for p in S if lo_ <= p['size'] <= hi_]
        if not P:
            continue
        ti = ' '.join(f'N={N}: {np.mean([p["true_in"].get(N, False) for p in P]):.0%}' for N in SIZES)
        L.append(f'|P| {lo_}-{hi_}  n={len(P)}  (true board among scored boards: {ti})')
        for name in names:
            L.append(f'   {name:44s} ' + ' '.join(f'{np.mean([p["regret"][(name, N)] for p in P]):7.1f}' for N in SIZES)
                     + '   gain 96->640: ' + (lambda m: f'{m[0]:+.1f} [{m[1]:+.1f},{m[2]:+.1f}]')(boot(P, (name, 640), (name, 96))))
    L.append('')
    # turning moves
    T = [(p, t) for p in Lp for t in p['turning'] if p['gply'] == t]
    first = {}
    for p, t in T:
        first.setdefault(p['id'], (p, t))
    if T:
        L.append(f'== v16 TURNING MOVES: {len(T)} moves in {len(first)} losses (avoided = picks a different move; '
                 f'mean regret of the pick at those moves) ==')
        for name in names:
            cells = []
            for N in SIZES:
                av = sum(1 for p, _ in T if p['picks'].get((name, N)) not in (None, p['played']))
                fa = sum(1 for p, _ in first.values() if p['picks'].get((name, N)) not in (None, p['played']))
                rg = np.mean([p['regret'][(name, N)] for p, _ in T if (name, N) in p['regret']])
                cells.append(f'{av:2d}/{len(T)} ({fa:2d}/{len(first)} first) {rg:5.0f}cp')
            L.append(f'{name:46s} ' + '  '.join(cells))
        L.append('   per move (N=96 / N=640 pick, true-board cp of game move -> pick):')
        for p, t in T:
            y = dict(zip(p['moves'], p['y']))
            def f(m):
                return f"{m}({y.get(m, float('nan')):+.0f})"
            L.append(f"   {p['id']} ply {t + 1:3d} |P|={p['size']:>8d} played {f(p['played']):16s} "
                     + ' '.join(f"{nm.split(' ')[0]}:{f(p['picks'].get((nm, 96)))}/{f(p['picks'].get((nm, 640)))}"
                                for nm in names if nm.split(' ')[0] in ('v16', 'LightGBM', 'Blend', 'A')))
        L.append('')
    # time
    L.append('== TIME: Stockfish scoring seconds per move on one Azure core (sum of per-board times; sampled set) ==')
    TP = S or pos
    for N in SIZES:
        t = np.array([p['secs'][N] for p in TP if N in p['secs']])
        big = np.array([p['secs'][N] for p in TP if N in p['secs'] and p['size'] > 10_000])
        L.append(f'  N={N:3d}: mean {t.mean():5.1f} s, median {np.median(t):5.1f}, p90 {np.percentile(t, 90):5.1f}; '
                 f'|P|>10k mean {big.mean() if len(big) else float("nan"):5.1f} s')
    return '\n'.join(L)


def main():
    pos = load(sys.argv[1])
    names = list(dict.fromkeys(n for p in pos for (n, _) in p['regret']))
    txt = report(pos, names)
    print(txt)
    if len(sys.argv) > 2:
        open(sys.argv[2], 'w').write(txt + '\n')
    if len(sys.argv) > 3:
        with open(sys.argv[3], 'w') as f:
            f.write('id,side,gply,kind,size,rule,N,pick,regret,secs\n')
            for p in pos:
                for (n, N), r in p['regret'].items():
                    f.write(f"{p['id']},{p['side']},{p['gply']},{p['kind']},{p['size']},\"{n}\",{N},{p['picks'][(n, N)]},{r:.1f},{p['secs'][N]:.2f}\n")


if __name__ == '__main__':
    main()

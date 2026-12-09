"""Variants v16 / A / B (ADR 0070) on v16's own arena games of Dec 9 (38 games, every own turn,
gen_moves.py data). Usage: v16_arena.py DATA_DIR losses.tsv [OUT.txt]"""
import csv, glob, os, pickle, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import rerank as rr
from scripts.opp_model import train_moves as tm

NAMES = ['v16: 0.7 mean / 0.3 worst 3', 'A: wm 0.5 worst 10 + hang 0.05', 'B: prob-wt 0.5 / CVaR10 + hang 0.05',
         'mix: 0.25 mean+0.25 pmean+0.5 CVaR10 + hang', 'v16 + hang 0.05', 'prob-wt 0.5 / CVaR10', 'wm 0.5 worst 10']


def main():
    pos = []
    for f in sorted(glob.glob(os.path.join(sys.argv[1], '*.pkl'))):
        for r in pickle.load(open(f, 'rb')):
            y = tm.labels(r); ok = ~np.isnan(y)
            if ok.sum() < 2:
                continue
            X, hand, _ = tm.featurize(r)
            nu = max(r['nu'], 1)
            pos.append(dict(X=X, y=y, ok=ok, id=r['id'], gply=r['gply'], played=r['played'], moves=r['moves'],
                            size=r['size'], hand=X[:, rr.F['hand']].astype(np.float64),
                            kshare=(np.asarray(r['ku']) + np.asarray(r['kk'])) / (nu + 2000)))
    loss = {row['id']: row for row in csv.DictReader(open(sys.argv[2]), delimiter='\t')}
    L = []
    L.append(f'v16 arena games Dec 9: {len({d["id"] for d in pos})} games, {len(pos)} positions (every own turn after the book)')
    L.append('regret = cp lost vs the best move on the true board (SF 20k nodes); soft king veto applied to all variants')
    games = sorted({d['id'] for d in pos}); gi = {g: i for i, g in enumerate(games)}
    G = np.array([gi[d['id']] for d in pos]); rng = np.random.default_rng(0)
    cnt = [np.bincount(rng.integers(0, len(games), len(games)), minlength=len(games)) for _ in range(2000)]
    base = rr.stats(pos, [rr.key(d, rr.V[NAMES[0]]) for d in pos])[0]
    played = []
    for d in pos:
        j = d['moves'].index(d['played']) if d['played'] in d['moves'] else None
        played.append(np.nanmax(d['y']) - d['y'][j] if j is not None and not np.isnan(d['y'][j]) else np.nan)
    played = np.array(played)
    L.append(f'sanity: offline v16 picks the game move in {np.mean([d["moves"][int(np.argmax(np.where(d["ok"], rr.key(d, rr.V[NAMES[0]]), -np.inf)))] == d["played"] for d in pos]):.0%} of positions; game-move regret {np.nanmean(played):.1f} cp, offline v16 {base.mean():.1f}')
    L.append('')
    sub = {'all': lambda d: True, 'lost games': lambda d: d['id'] in loss, 'won/drawn games': lambda d: d['id'] not in loss}
    for sname, sf in sub.items():
        idx = np.array([sf(d) for d in pos])
        L.append(f'[{sname}] n={idx.sum()}')
        L.append(f"  {'variant':46s} {'regret':>7s} {'>200cp':>7s} {'kingcap':>8s}  {'vs v16 [95% CI, games]':>26s}  better/worse")
        for n in NAMES:
            reg, _, _ = rr.stats(pos, [rr.key(d, rr.V[n]) for d in pos])
            kc = np.array([d['y'][int(np.argmax(np.where(d['ok'], rr.key(d, rr.V[n]), -np.inf)))] <= -tm.CAP for d in pos])
            diff = (reg - base) * idx
            gs = np.bincount(G, weights=diff, minlength=len(games)); gn = np.bincount(G, weights=idx.astype(float), minlength=len(games))
            bs = [(c * gs).sum() / max((c * gn).sum(), 1) for c in cnt]
            lo, hi = np.percentile(bs, [2.5, 97.5])
            L.append(f'  {n:46s} {reg[idx].mean():7.1f} {np.mean(reg[idx] > 200):7.1%} {kc[idx].mean():8.2%}  {diff[idx].mean():+8.1f} [{lo:+6.1f},{hi:+6.1f}]   {int((diff[idx] < 0).sum())}/{int((diff[idx] > 0).sum())}')
        L.append('')
    # turning moves of the losses
    L.append('Turning moves of the 14 losses (losses.tsv): true-board cp after the move (our side; -10000 = king capturable)')
    L.append(f"  {'game':9s} {'ply':>4s} {'game move':16s} {'v16 offline':16s} {'A':16s} {'B':16s} {'blend':16s} best")
    for gid, row in loss.items():
        tmoves = [m.strip() for m in row['turning_move'].replace('(', ',').replace(')', ',').replace(';', ',').split(',')]
        tm_set = {w for t in tmoves for w in t.split() if len(w) in (4, 5) and w[1].isdigit()}
        for d in [d for d in pos if d['id'] == gid and d['played'] in tm_set]:
            def pick(n):
                j = int(np.argmax(np.where(d['ok'], rr.key(d, rr.V[n]), -np.inf)))
                return f"{d['moves'][j]}({d['y'][j]:+.0f})"
            jp = d['moves'].index(d['played'])
            jb = int(np.nanargmax(d['y']))
            L.append(f"  {gid:9s} {d['gply']:4d} {d['played'] + '(' + format(d['y'][jp], '+.0f') + ')':16s} {pick(NAMES[0]):16s} {pick(NAMES[1]):16s} {pick(NAMES[2]):16s} {pick(NAMES[3]):16s} {d['moves'][jb]}({d['y'][jb]:+.0f})")
    txt = '\n'.join(L); print(txt)
    if len(sys.argv) > 3:
        open(sys.argv[3], 'w').write(txt + '\n')


if __name__ == '__main__':
    main()

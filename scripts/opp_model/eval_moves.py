"""Evaluate a trained move scorer (ADR 0071): game-bootstrap CIs on held-out data, and the ADR 0070 replay
positions from our own v11-v15 games (never used in training).

Usage: eval_moves.py LGBM_MODEL.txt DATA_DIR [REPLAY_RAW.jsonl.gz VIEWS.json]
"""
import gzip
import json
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.opp_model import train_moves as tm  # noqa: E402


def boot(pos, sa, sb, n=2000, seed=0):
    """Mean regret difference a - b (cp) with a 95% CI, resampling games."""
    games = {}
    for d, a, b in zip(pos, sa, sb):
        ra = tm.regret([d], [a])[0]; rb = tm.regret([d], [b])[0]
        games.setdefault(d['id'], []).append(ra - rb)
    keys = list(games)
    rng = np.random.default_rng(seed)
    allv = [x for k in keys for x in games[k]]
    bs = [np.mean([x for k in rng.choice(keys, len(keys)) for x in games[k]]) for _ in range(n)]
    return np.mean(allv), np.percentile(bs, 2.5), np.percentile(bs, 97.5)


def replay_rows(raw_path, views_path):
    """ADR 0070 replay positions converted to the gen_moves.py layout (the bot's own 96 boards = linear
    top 64 + first 32 uniform). k200/h200 are not in that data: scaled from the top-2,000 counts."""
    views = json.load(open(views_path))
    out = []
    for line in gzip.open(raw_path, 'rt'):
        r = json.loads(line)
        if 'error' in r:
            continue
        tags = r['S_tags']
        rank = {t: i for i, ts in enumerate(tags) for t in ts}
        idx = [rank[f'l{j}'] for j in range(64) if f'l{j}' in rank]
        top_n = len(idx)
        for j in range(64):
            if len(idx) >= 96:
                break
            i = rank.get(f'u{j}')
            if i is not None and i not in idx:
                idx.append(i)
        V = np.array([[np.nan if x is None else x for x in r['V'][i]] for i in idx], np.float32)
        R = np.array([r['RAW'][i] for i in idx], np.float32)
        lin = np.array([r['S_lin'][i] for i in idx], np.float32)
        plin = np.array(r['lin'], np.float64)
        m = plin.max()
        view = views[f"{r['id']}:{r['ply']}"]
        import chess
        pt = lambda c: 0 if c in '?-' else chess.Piece.from_symbol(c).piece_type
        mv = [chess.Move.from_uci(u) for u in r['moves']]
        risk = [r['risk'][u] for u in r['moves']]
        g = dict(id=r['id'], ply=r['ply'], gply=r['ply'], size=r['P'], moves=r['moves'], V=V, R=R, lin=lin,
                 top=np.arange(len(idx)) < (top_n if r['P'] > 96 else 0),
                 pool_lse=float(m + np.log(np.exp(plin - m).sum())), pool_min=float(plin.min()), pool_k=len(plin),
                 ku=np.array([x['ku'] for x in risk]), hu=np.array([x['hu'] for x in risk]), nu=risk[0]['nu'],
                 kk=np.array([x['ku'] + x['kx'] for x in risk]), hk=np.array([x['hk'] for x in risk]),
                 k200=np.array([x['kx'] for x in risk]) / 10, h200=np.array([x['hk'] for x in risk]) / 10,
                 piece=np.array([pt(view[x.from_square]) for x in mv]), took=np.array([pt(view[x.to_square]) for x in mv]),
                 true=[r['true'].get(u) for u in r['moves']], kind=r['kind'], bad=r['bad'], elo=1600, opp='')
        out.append(g)
    return out


def main():
    import lightgbm as lgb
    bst = lgb.Booster(model_file=sys.argv[1])
    pos = tm.load([sys.argv[2]])
    lines = []
    for s in ('test', 'team', 'val'):
        P = [d for d in pos if d['split'] == s]
        if not P:
            continue
        sl = [bst.predict(d['X']) for d in P]
        for name, key in (('v16 hand', 'hand'), ('variant A', 'handA')):
            m, lo, hi = boot(P, sl, [d[key] for d in P])
            lines.append(f'{s:5s} lgbm - {name:9s}: {m:+6.1f} cp [{lo:+6.1f}, {hi:+6.1f}]  (n = {len(P)} positions, '
                         f'{len({d["id"] for d in P})} games)')
    if len(sys.argv) > 4:
        rows = replay_rows(sys.argv[3], sys.argv[4])
        lines.append(f'\nADR 0070 replay positions from our own games (n = {len(rows)}; true labels 100k nodes):')
        kinds = sorted({r['kind'] for r in rows})
        res = {}
        for r in rows:
            X, hand, handA = tm.featurize(r)
            y = tm.labels(r)
            ok = ~np.isnan(y)
            picks = {}
            for name, s in (('v16', hand), ('A', handA), ('lgbm', bst.predict(X))):
                s = np.where(ok, s, -np.inf) if ok.any() else s
                picks[name] = r['moves'][int(np.argmax(s))]
            res.setdefault(r['kind'], []).append((r, y, picks))
        for k in kinds:
            items = res[k]
            cells = []
            for name in ('v16', 'A', 'lgbm'):
                avoid = sum(1 for r, y, p in items if p[name] != r['bad'])
                reg = [np.nanmax(y) - y[r['moves'].index(p[name])] for r, y, p in items
                       if not np.isnan(y).all() and not np.isnan(y[r['moves'].index(p[name])])]
                cells.append(f'{name} avoid {avoid:3d}/{len(items):<3d} regret {np.mean(reg):6.1f}')
            lines.append(f'  {k}: ' + ' | '.join(cells))
    print('\n'.join(lines))


if __name__ == '__main__':
    main()

"""Survival by list size and spread of the top boards, for one or more weight files (ADR 0058).

    python scripts/opp_model/bysize.py WEIGHTS.json[,WEIGHTS2.json...] DATA_DIR [DATA_DIR ...]

Generalises docs/results/2026-12-08-opp-model-stage1/bysize.py (same test split: game hash < 15, same
estimator, same random seed): weights and data are arguments, and several weight files are compared on
the same positions. Threat weights are ignored (the deployed scorer is the 64 x 13 per-move table).
Dev only (NumPy + chess).
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import pickle
import random
import sys
from pathlib import Path

import chess
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from bot import opp_model as om  # noqa: E402

BUCKETS = [(97, 1000), (1000, 10000), (10000, 100000), (100000, 400000), (400000, 2000000)]


def h(x: str) -> int:
    return int(hashlib.sha256(x.encode()).hexdigest(), 16) % 100


def main() -> None:
    weights = {Path(p).parent.name + '/' + Path(p).name: json.loads(Path(p).read_text())['w']
               for p in sys.argv[1].split(',')}
    files = sorted(f for d in sys.argv[2:] for f in glob.glob(os.path.join(d, '*.pkl')))
    rows = []
    for f in files:
        with open(f, 'rb') as fh:
            for r in pickle.load(fh):
                if r.get('wide') is not None and h(r['id']) < 15:
                    rows.append({k: r[k] for k in ('id', 'side', 'last', 'seen', 'ply', 'view', 'size', 'wide', 'boards')})
    print('test positions with 4,000-board samples:', len(rows), 'game-sides', len({(r['id'], r['side']) for r in rows}))
    for name, w in weights.items():
        stat = {b: [] for b in BUCKETS}
        div = []
        rng = random.Random(0)
        for r in rows:
            side = chess.WHITE if r['side'] == 'w' else chess.BLACK
            enemy = not side
            mem = om.memory_from(r['last'], r['seen'], r['ply'])
            T = np.array(om.move_table(w, r['view'], mem, side, r['ply']), np.float64).reshape(64, 13)
            off = 0 if enemy == chess.WHITE else 6

            def score(codes):
                c = np.where(codes > 0, codes + off, 0)
                return T[np.arange(64), c].sum(-1)
            wide = r['wide'].astype(np.int64)
            true = r['boards'][0].astype(np.int64)
            s = score(wide)
            st = score(true[None])[0]
            P = r['size']
            rank = (s > st).mean() * P
            for b in BUCKETS:
                if b[0] <= P < b[1]:
                    stat[b].append((rank < 1000, rank < 64, min(1, 1000 / P), 64 / P, rank < 32, rank < 96, rank / P))
            if P > 4000:
                top = np.argsort(-s)[:64]
                rnd = rng.sample(range(len(wide)), 64)

                def d(ix):
                    X = wide[ix]
                    ham = (X[:, None, :] != X[None, :, :]).sum(-1)
                    kings = len({int(np.argmax(x == 6)) for x in X})
                    return ham[np.triu_indices(64, 1)].mean(), kings
                div.append(d(top) + d(rnd))
        print(f"\n== {name}")
        print(f"{'list size':>16} {'n':>5} {'top1000':>8} {'random':>7} {'top32':>6} {'top64':>6} {'random':>7} {'top96':>6} {'pctile':>7}")
        for b, v in stat.items():
            if v:
                a = np.array(v, float).mean(0)
                print(f"{b[0]:>7}-{b[1]:<8} {len(v):5d} {a[0]:8.2f} {a[2]:7.3f} {a[4]:6.2f} {a[1]:6.2f} {a[3]:7.4f} {a[5]:6.2f} {a[6]:7.3f}")
        if div:
            D = np.array(div).mean(0)
            print(f"diversity (|P|>4000, n={len(div)}): top64 mean squares differing {D[0]:.1f}, distinct enemy "
                  f"king squares {D[1]:.1f}; random64 {D[2]:.1f}, {D[3]:.1f}")


if __name__ == '__main__':
    main()

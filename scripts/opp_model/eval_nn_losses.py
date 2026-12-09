"""ADR 0063: true-board survival on our own v11/v12 arena games (gen_pool.py data), linear order vs the net.

Usage: eval_nn_losses.py NN_JSON POOL_DIR LIST_JSONL
Per game and overall: share of our turns (|P| > 96) where the true board is among the 64 (and 32) boards
each ranking sends to Stockfish, plus enemy-king squares covered by those 64.
"""
import glob
import json
import os
import pickle
import sys
from pathlib import Path

import chess
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from bot import opp_model as om  # noqa: E402
from bot.opp_nn import OppNN  # noqa: E402


def main():
    nn = OppNN.load(sys.argv[1])
    meta = {json.loads(l)['path'].split('/')[-1][:-5] + json.loads(l)['side']: json.loads(l) for l in open(sys.argv[3])}
    rows = [r for f in sorted(glob.glob(os.path.join(sys.argv[2], '*.pkl'))) for r in pickle.load(open(f, 'rb'))]
    per = {}
    kmax = int(os.environ.get('NN_POOL', '1000'))   # the bot reranks the linear top om_pool (1,000)
    for r in rows:
        if len(r['pool']) > kmax:
            r['pool'], r['lin'] = r['pool'][:kmax], r['lin'][:kmax]
            if r['tidx'] >= kmax:
                r['tidx'] = -1
        if r['size'] <= 96 or len(r['pool']) < 2:
            continue
        side = chess.WHITE if r['side'] == 'w' else chess.BLACK
        mem = om.memory_from(r['last'], r['seen'], r['ply'])
        boards = [om.board_from(r['view'], c, side) for c in r['pool']]
        s = nn.scores(boards, r['lin'], r['view'], mem, side, r['ply'], r['size'])
        order = np.argsort(-s, kind='stable')
        t = r['tidx']
        rn = int(np.where(order == t)[0][0]) if t >= 0 else 10 ** 9
        rl = t if t >= 0 else 10 ** 9
        ks = np.where(r['pool'] == chess.KING, np.arange(64)[None, :], -1).max(1)
        g = per.setdefault(r['id'] + r['side'], [])
        g.append((rl < 64, rn < 64, rl < 32, rn < 32, t >= 0, len(set(ks[:64].tolist()) - {-1}),
                  len(set(ks[order[:64]].tolist()) - {-1})))
    print('| game | ver | opp | result | turns | true in pool | lin top64 | nn top64 | lin top32 | nn top32 | kings lin/nn |')
    print('| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |')
    allv, lostv = [], []
    for key, v in per.items():
        m = meta.get(key, {})
        a = np.array(v, float)
        allv += v
        if m.get('lost'):
            lostv += v
        print(f"| {key[:-1]} | {m.get('ver', '')} | {m.get('opp', '')} | {'loss' if m.get('lost') else 'win/draw'} | {len(v)} | "
              f"{a[:, 4].mean():.2f} | {a[:, 0].mean():.2f} | {a[:, 1].mean():.2f} | {a[:, 2].mean():.2f} | {a[:, 3].mean():.2f} | "
              f"{a[:, 5].mean():.1f}/{a[:, 6].mean():.1f} |")
    for name, v in (('ALL games', allv), ('LOSSES only', lostv)):
        a = np.array(v, float)
        print(f"\n{name}: {len(v)} turns with |P| > 96; true in pool {a[:, 4].mean():.3f}; top64 lin {a[:, 0].mean():.3f} -> nn "
              f"{a[:, 1].mean():.3f}; top32 lin {a[:, 2].mean():.3f} -> nn {a[:, 3].mean():.3f}; king squares in top64 "
              f"{a[:, 5].mean():.2f} -> {a[:, 6].mean():.2f}; turns nn gains {int(((a[:, 1] == 1) & (a[:, 0] == 0)).sum())}, "
              f"loses {int(((a[:, 1] == 0) & (a[:, 0] == 1)).sum())}")


if __name__ == '__main__':
    main()

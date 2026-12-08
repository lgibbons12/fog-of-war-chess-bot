"""Compare ways to fill msf_om1's 96 Stockfish boards from P (ADR 0058 follow-up), offline.

    python scripts/opp_model/mixes.py WEIGHTS.json DATA_DIR [DATA_DIR ...]

Mixes, each 96 boards: (top T by model score over all of P) + (U uniform draws) + (W draws by model weight),
uniform and weighted draws taken from the boards not already chosen (ADR 0061):
  A  64 top + 32 uniform           (msf_om1 as built)
  B  96 top
  C  96 drawn by model weight
  D  32 top + 64 drawn by model weight
  E  32 top + 64 uniform
  U0 96 uniform                     (msf_cd_bc)
Test positions only (game hash < 15, the train_linear/bysize split) that carry a 4,000-board uniform sample.

Survival (true board among the 96), estimated per position like train_linear.wide_eval:
  rank = share of sampled boards scoring above the true one x |P|;  top part holds it iff rank < T;
  uniform part: 1 - (1 - 1/|P|)^U;  weighted part: 1 - (1 - q)^W with q = model probability of the true
  board over P (softmax at temperature 1, estimated from the sample);  combined as 1 - prod(1 - each).
Spread (|P| > 4,000), on the sample as a stand-in for P: the T top-scoring sampled boards, U random ones and
W drawn by weight without replacement; mean squares differing between pairs, distinct enemy king squares,
and king cover = share of positions where the true enemy king square is among the chosen boards' kings.
Dev only (NumPy + chess). Deterministic (random.Random(0) / numpy default_rng(0)).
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

MIXES = {"A 64top+32unif": (64, 32, 0), "B 96top": (96, 0, 0), "C 96wtd": (0, 0, 96),
         "D 32top+64wtd": (32, 0, 64), "E 32top+64unif": (32, 64, 0), "U0 96unif": (0, 96, 0)}
BUCKETS = [(97, 1000), (1000, 10000), (10000, 100000), (100000, 400000), (400000, 2000000)]
KING = 6


def h(x: str) -> int:
    return int(hashlib.sha256(x.encode()).hexdigest(), 16) % 100


def main() -> None:
    w = json.loads(Path(sys.argv[1]).read_text())['w']
    files = sorted(f for d in sys.argv[2:] for f in glob.glob(os.path.join(d, '*.pkl')))
    rng = random.Random(0)
    nrng = np.random.default_rng(0)
    surv = {m: {b: [] for b in BUCKETS} for m in MIXES}
    spread = {m: [] for m in MIXES}
    npos = 0
    for f in files:
        with open(f, 'rb') as fh:
            rows = pickle.load(fh)
        for r in rows:
            if r.get('wide') is None or h(r['id']) >= 15:
                continue
            npos += 1
            side = chess.WHITE if r['side'] == 'w' else chess.BLACK
            mem = om.memory_from(r['last'], r['seen'], r['ply'])
            T = np.array(om.move_table(w, r['view'], mem, side, r['ply']), np.float64).reshape(64, 13)
            off = 0 if (not side) == chess.WHITE else 6

            def score(codes):
                c = np.where(codes > 0, codes + off, 0)
                return T[np.arange(64), c].sum(-1)
            wide = r['wide'].astype(np.int64)
            true = r['boards'][0].astype(np.int64)
            s, st = score(wide), score(true[None])[0]
            P = r['size']
            rank = ((s > st).sum() + 0.5 * (s == st).sum()) / len(s) * P
            mx = max(s.max(), st)
            q = min(1.0, np.exp(st - mx) / (P * np.mean(np.exp(s - mx))))
            bucket = next((b for b in BUCKETS if b[0] <= P < b[1]), None)
            king_true = int(np.argmax(true == KING)) if (true == KING).any() else -1
            order = np.argsort(-s)
            p = np.exp(s - s.max())
            p /= p.sum()
            for m, (nt, nu, nw) in MIXES.items():
                miss = (0.0 if rank < nt else 1.0) * (1 - 1 / P) ** nu * (1 - q) ** nw
                if bucket:
                    surv[m][bucket].append(1 - miss)
                if P > 4000:
                    top = list(order[:nt])
                    tops = set(top)
                    rest = [i for i in range(len(wide)) if i not in tops]
                    uni = rng.sample(rest, nu)
                    taken = set(top) | set(uni)
                    if nw:
                        pr = p.copy()
                        pr[list(taken)] = 0
                        pr /= pr.sum()
                        wtd = list(nrng.choice(len(wide), size=nw, replace=False, p=pr))
                    else:
                        wtd = []
                    X = wide[top + uni + wtd]
                    ham = (X[:, None, :] != X[None, :, :]).sum(-1)
                    kings = {int(np.argmax(x == KING)) for x in X if (x == KING).any()}
                    spread[m].append((ham[np.triu_indices(len(X), 1)].mean(), len(kings), king_true in kings))
    print(f"test positions with 4,000-board samples: {npos}")
    print("\nsurvival: chance the true board is among the 96 Stockfish boards")
    print(f"{'list size':>16} {'n':>5} " + ' '.join(f"{m:>22}" for m in MIXES))
    for b in BUCKETS:
        n = len(surv["U0 96unif"][b])
        if n:
            print(f"{b[0]:>7}-{b[1]:<8} {n:5d} " + ' '.join(f"{np.mean(surv[m][b]):22.3f}" for m in MIXES))
    big = {m: [x for b in BUCKETS[1:] for x in surv[m][b]] for m in MIXES}
    print(f"{'|P| > 1,000':>16} {len(big['U0 96unif']):5d} " + ' '.join(f"{np.mean(big[m]):22.3f}" for m in MIXES))
    print(f"\nspread on the sample, |P| > 4,000 (n = {len(spread['U0 96unif'])})")
    print(f"{'mix':>22} {'mean sq differing':>18} {'king squares':>13} {'king cover':>11}")
    for m in MIXES:
        D = np.array(spread[m], float).mean(0)
        print(f"{m:>22} {D[0]:18.1f} {D[1]:13.1f} {D[2]:11.3f}")


if __name__ == '__main__':
    main()

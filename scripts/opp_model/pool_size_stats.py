"""ADR 0064 addendum: how often the true board is in the linear top K of all of P (K = 64..5,000), by list size,
on held-out positions of gen_pool.py data stored at pool 5,000. Usage: pool_size_stats.py POOL_DIR..."""
import glob
import os
import pickle
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.opp_model.train_linear import split_of  # noqa: E402

KS = (64, 96, 1000, 2000, 3000, 5000)
BUCKETS = [(97, 1000), (1000, 10_000), (10_000, 100_000), (100_000, 400_000), (400_000, 10 ** 9), (97, 10 ** 9)]
rows = [(r['size'], r['tidx']) for d in sys.argv[1:] for f in sorted(glob.glob(os.path.join(d, 'p*.pkl')))
        for r in pickle.load(open(f, 'rb')) if split_of(r) in ('test', 'team') and r['size'] > 96]
print('| list size | n | ' + ' | '.join(f'lin top {k:,}' for k in KS) + ' |')
print('| --- | --- | ' + ' | '.join('---' for _ in KS) + ' |')
for lo, hi in BUCKETS:
    b = [t for s, t in rows if lo <= s < hi]
    if b:
        lab = f'{lo:,}-{hi:,}' if hi < 10 ** 9 else (f'{lo:,}+' if lo > 97 else 'all > 96')
        print(f'| {lab} | {len(b)} | ' + ' | '.join(f'{np.mean([0 <= t < k for t in b]):.3f}' for k in KS) + ' |')

"""Training data for the stage-1b neural reranker (ADR 0063): the linear model's top pool per position.

Like gen.py (same belief replay, same split hash), but at each of the observer's turns with |P| > 1 it
runs the deployed linear model over ALL of P in Rust (``score_top_k``, as msf_om1/om2 do in play) and
stores the top POOL boards (hidden-square codes, int8[k, 64]) with their linear scores, the index of the
true board in that pool (-1 if the linear model did not put it there), and 32 uniform boards from P.

Usage: gen_pool.py LIST OUTDIR shard nshards [POOL]
LIST: jsonl of {path, side, elo_opp, opp, src}; relative paths are resolved against GAMES_ROOT env.
Writes OUTDIR/p<shard>_<chunk>.pkl every 10 games.
"""
import json
import os
import pickle
import sys
import time

import chess
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from referee import FowBoard, observation  # noqa: E402
from bot.agents import REGISTRY  # noqa: E402
from bot.agents.misty_sf_agent import MistySfAgent  # noqa: E402
from bot.opp_model import move_table  # noqa: E402
from scripts.opp_model.gen import hidden_codes  # noqa: E402

MistySfAgent._start_engine = lambda self: None
MAX_PLY = 160
CHUNK = 10
N_UNI = 32


def main():
    lst, outdir, shard, nsh = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    pool = int(sys.argv[5]) if len(sys.argv) > 5 else 1000
    root = os.environ.get('GAMES_ROOT', '')
    os.makedirs(outdir, exist_ok=True)
    items = [json.loads(line) for line in open(lst)][shard::nsh]
    done = {f for f in os.listdir(outdir) if f.startswith(f'p{shard}_')}
    rows, t0 = [], time.time()
    for n, it in enumerate(items):
        if f'p{shard}_{n // CHUNK}.pkl' in done:
            continue
        path = it['path'] if os.path.isabs(it['path']) else os.path.join(root, it['path'])
        try:
            g = json.load(open(path))
        except OSError:
            g = None
        side = chess.WHITE if it['side'] == 'w' else chess.BLACK
        enemy = not side
        moves = [f['move'] for f in g['frames'][1:]] if g else []
        b = FowBoard()
        ag = REGISTRY['msf_om1'](side, 180.0, 2.0, 0)
        ag.diag = False
        last = ['.'] * 64
        seen = np.full(64, -1, np.int16)
        try:
            for i, u in enumerate(moves[:MAX_PLY]):
                view = observation(b, side)
                ag.observe(view)
                for sq, c in enumerate(view):
                    if c != '?':
                        last[sq] = c
                        seen[sq] = i
                m = chess.Move.from_uci(u)
                if b.turn == side:
                    size = ag.enum.size
                    if i >= 2 and size > 1 and not ag.failed:
                        true = chess.Board(b.fen())
                        tc = hidden_codes(true, view, enemy)
                        table = move_table(ag._om_w, ag.tracker.current, ag._om_mem, side, ag.ply)
                        idx, sc, scanned = ag.enum._pstate.score_top_k(table, min(pool, size), 60.0)
                        fens = list(ag.enum._pstate.get_by_index(list(idx)))
                        codes = np.stack([hidden_codes(chess.Board(f), view, enemy) for f in fens])
                        hit = np.where((codes == tc).all(1))[0]
                        uni = np.stack([hidden_codes(x, view, enemy) for x in ag._boards(N_UNI)])
                        # true board's linear score (table up to a shared constant)
                        off = 0 if enemy == chess.WHITE else 6
                        ts = sum(table[sq * 13 + off + int(tc[sq])] for sq in range(64) if tc[sq])
                        rows.append(dict(id=g['id'], side=it['side'], ply=i, elo=it['elo_opp'],
                                         opp=it.get('opp', ''), src=it['src'], size=size, scanned=scanned,
                                         view=view, last=''.join(last), seen=seen.copy(), true=tc,
                                         pool=codes, lin=np.asarray(sc, np.float32),
                                         tidx=int(hit[0]) if len(hit) else -1, tlin=float(ts),
                                         in_p=bool((uni == tc).all(1).any()) or len(hit) > 0, uni=uni))
                    ag.record(m)
                b.push(m)
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException as e:
            print('ERR', it['path'], repr(e), file=sys.stderr, flush=True)
        if (n + 1) % CHUNK == 0 or n + 1 == len(items):
            with open(os.path.join(outdir, f'p{shard}_{n // CHUNK}.pkl'), 'wb') as f:
                pickle.dump(rows, f, protocol=4)
            rows = []
            print(f'{n + 1}/{len(items)} game-sides, {time.time() - t0:.0f}s', file=sys.stderr, flush=True)


if __name__ == '__main__':
    main()

"""Raw training data for the opponent-position models (ADR 0058).

Replays arena games through Misty's exact belief (msf_cd's PEnumerator, observations only) from one
side's view. At each of that side's turns from ply 2 with |P| > 1, stores the true board and K boards
drawn uniformly from P (boards equal to the true one dropped), as hidden-square contents only, plus
the observation and our memory of every square (last thing seen there, plies since). Any model's
inputs can be rebuilt from this (bot/opp_model.py: rebuild boards with ``board_from``).

Usage: gen.py LIST OUTDIR shard nshards [K]
LIST: jsonl of {path, side ('w'|'b' = the observer), elo_opp, opp, src, tier}.
Writes OUTDIR/s<shard>_<chunk>.pkl every 25 games (safe to stop at any time).
"""
import json
import os
import pickle
import random
import sys
import time

import chess
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from referee import FowBoard, observation  # noqa: E402
from bot.agents import REGISTRY  # noqa: E402
from bot.agents.misty_sf_agent import MistySfAgent  # noqa: E402

MistySfAgent._start_engine = lambda self: None
MAX_PLY = 160
CHUNK = 25
WIDE = 4000   # held-out games: every second own turn also stores a 4,000-board uniform sample


def is_test(gid: str) -> bool:
    """Same split as train_linear.py: 15% of games by hash of the id."""
    import hashlib
    return int(hashlib.sha256(gid.encode()).hexdigest(), 16) % 100 < 15


def hidden_codes(b: chess.Board, view: str, enemy: chess.Color) -> np.ndarray:
    """int8[64]: on hidden squares, enemy piece type (1-6) or 0; 0 on visible squares."""
    out = np.zeros(64, np.int8)
    for sq in chess.SquareSet(b.occupied_co[enemy]):
        if view[sq] == '?':
            out[sq] = b.piece_type_at(sq)
    return out


def main():
    lst, outdir, shard, nsh = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    k = int(sys.argv[5]) if len(sys.argv) > 5 else 31
    os.makedirs(outdir, exist_ok=True)
    items = [json.loads(line) for line in open(lst)][shard::nsh]
    rows, chunk, t0 = [], 0, time.time()
    done = {f for f in os.listdir(outdir) if f.startswith(f's{shard}_')}
    # Crash recovery (gen_boot.py restarts a dead worker): .cur names the game in progress, and
    # games listed in .bad are skipped, so a game that kills the process (OOM, Rust abort) is skipped.
    bad_path, cur_path = (os.path.join(outdir, f's{shard}.{x}') for x in ('bad', 'cur'))
    bad = {int(x) for x in open(bad_path).read().split()} if os.path.exists(bad_path) else set()
    for n, it in enumerate(items):
        if f's{shard}_{n // CHUNK}.pkl' in done:
            continue
        with open(cur_path, 'w') as f:
            f.write(str(n))
        g = json.load(open(it['path']))
        side = chess.WHITE if it['side'] == 'w' else chess.BLACK
        enemy = not side
        side_par = 0 if side == chess.WHITE else 1
        moves = [f['move'] for f in g['frames'][1:]]
        if n in bad:
            print('SKIP', n, g['id'], it['side'], file=sys.stderr, flush=True)
            moves = []
        b = FowBoard()
        ag = REGISTRY['msf_cd_bc'](side, 180.0, 2.0, 0)   # 1M belief cap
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
                        drawn = [hidden_codes(x, view, enemy) for x in ag._boards(k + 1)]
                        others = [x for x in drawn if not np.array_equal(x, tc)]
                        cands = others[:k]
                        if cands:
                            rows.append(dict(id=g['id'], side=it['side'], ply=i, elo=it['elo_opp'],
                                             opp=it.get('opp', ''), src=it['src'], tier=it.get('tier', ''),
                                             size=size, hit=len(others) < len(drawn), view=view,
                                             last=''.join(last), seen=seen.copy(),
                                             boards=np.stack([tc] + cands),
                                             wide=(np.stack([hidden_codes(x, view, enemy) for x in ag._boards(WIDE)])
                                                   if is_test(g['id']) and i % 4 == side_par else None)))
                    ag.record(m)
                b.push(m)
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException as e:  # keep going; note the game (BaseException: pyo3 PanicException)
            print('ERR', g['id'], repr(e), file=sys.stderr, flush=True)
        if (n + 1) % CHUNK == 0 or n + 1 == len(items):
            with open(os.path.join(outdir, f's{shard}_{n // CHUNK}.pkl'), 'wb') as f:
                pickle.dump(rows, f)
            rows = []
            print(f'{n + 1}/{len(items)} games, {time.time() - t0:.0f}s', file=sys.stderr, flush=True)


if __name__ == '__main__':
    main()

"""Training data for the learned move scorer (ADR 0071). Same interface as gen.py, so gen_boot.py /
azure_gen.py can run it (FOW_SCRIPT=gen_moves.py).

Replays arena games from one side's view through v16 (`msf_om2tg`: Misty belief, 80/20 model trim, the
bot's own 96 boards = linear top 64 + 32 uniform). At every second own turn from ply 6 (not in the
book, |P| > 1, at least 3 legal moves) it stores, model-agnostic:

- V   float16 [96, M]: the bot's own per-board value of every legal move (`_value`, Stockfish 500 nodes;
      NaN where the move is not pseudo-legal on that board), R int16: the raw centipawns behind it;
- lin float32 [96]: linear-model score of each board; top bool [96]: model-top board (else uniform);
  pool_lse / pool_min / pool_k: log-sum-exp, minimum and size of the linear top-1,000 (with |P| and the
  uniform boards' scores this gives each board's full-belief probability, ADR 0070);
- per move: king-capturable and piece-hangs counts on 512 uniform boards (ku, hu) and on the model's
  top 2,000 boards (kk, hk) and on its top 200 (k200, h200); moved piece type; visible captured
  piece type;
- labels: every legal move on the TRUE board: Stockfish 20,000 nodes (cp, our side), -10000 if our king
  can be taken, +10000 if we take theirs; None if the move is impossible on the true board.

Usage: gen_moves.py LIST OUTDIR shard nshards [EVERY]   (EVERY = every n-th own turn, default 2;
gen_boot.py passes azure_gen.py's --k here, so use --k 4 there for every 4th turn)
LIST: jsonl of {path, side ('w'|'b' = the observer), elo_opp, opp, src, tier}.
Writes OUTDIR/s<shard>_<chunk>.pkl every 5 game-sides (safe to stop at any time).
"""
import json
import math
import os
import pickle
import sys
import time

import chess
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from referee import FowBoard, observation  # noqa: E402
from bot.agents import REGISTRY  # noqa: E402
from bot.agents.misty_sf_agent import SAFETY_BOARDS, stockfish_ok  # noqa: E402
from bot.opp_model import move_table  # noqa: E402

AGENT = os.environ.get('FOW_AGENT', 'msf_om2tg')
MAX_PLY = 160
CHUNK = 5
LABEL_NODES = int(os.environ.get('FOW_LABEL_NODES', '20000'))
SF_NODES = 500
CODE = {None: 0}
for _c, _pt in enumerate('PNBRQK'):
    CODE[_pt] = _c + 1
    CODE[_pt.lower()] = _c + 7


def lin_of(board, table):
    s = 0.0
    for sq, p in board.piece_map().items():
        s += table[sq * 13 + CODE[p.symbol()]]
    return s


def ptype(c):
    return 0 if c in '?-' else chess.Piece.from_symbol(c).piece_type


def position(ag, b, view, side, eng):
    legal = ag.tracker.legal_moves()
    if len(legal) < 3:
        return None
    size = ag.enum.size
    table = move_table(ag._om_w, ag.tracker.current, ag._om_mem, side, ag.ply)
    if size > 96:
        boards = ag._om_boards(96)
        idx, plin, _ = ag.enum._pstate.score_top_k(table, min(1000, size), 60.0)
        plin = np.asarray(plin, np.float64)
        top_n = min(ag.om_top, len(boards))
    else:
        boards = ag._boards(96)
        plin = np.array([lin_of(x, table) for x in boards])
        top_n = 0
    if not boards:
        return None
    nb, nm = len(boards), len(legal)
    m_ = plin.max()
    V = np.full((nb, nm), np.nan, np.float16)
    R = np.zeros((nb, nm), np.int16)
    cache = {}
    for i, bb in enumerate(boards):
        for j, mv in enumerate(legal):
            v = ag._value(bb, mv, SF_NODES, cache)
            if v is not None:
                V[i, j] = v
                R[i, j] = int(max(-32000, min(32000, ag._raw)))
    lin = np.array([lin_of(x, table) for x in boards], np.float32)
    # king / hang flags: 512 uniform + model top 2,000
    uni = ag._boards(SAFETY_BOARDS)
    ru = ag._risk_many(uni, legal)
    kk = hk = k2 = h2 = np.zeros(nm, np.int16)
    if size > SAFETY_BOARDS:
        kidx, _, _ = ag.enum._pstate.score_top_k(table, min(2000, size), 60.0)
        from bot.agents.misty_sf_agent import _fow_board
        kb = [_fow_board(f) for f in ag.enum._pstate.get_by_index(list(kidx))]
        kb = [x for x in kb if x.turn == side]
        rk = ag._risk_many(kb, legal)
        rk2 = ag._risk_many(kb[:200], legal)
        kk = np.array([rk[m][0] for m in legal], np.int16); hk = np.array([rk[m][1] for m in legal], np.int16)
        k2 = np.array([rk2[m][0] for m in legal], np.int16); h2 = np.array([rk2[m][1] for m in legal], np.int16)
    # labels on the true board
    true = []
    truth = chess.Board(b.fen())
    for mv in legal:
        if not truth.is_pseudo_legal(mv):
            true.append(None); continue
        cap = truth.piece_at(mv.to_square)
        if cap is not None and cap.piece_type == chess.KING:
            true.append(10000); continue
        a = truth.copy(stack=False); a.push(mv)
        k = a.king(side)
        if k is None or a.is_attacked_by(not side, k):
            true.append(-10000); continue
        if not stockfish_ok(a):
            true.append(None); continue
        try:
            true.append(int(-eng.evaluate(a.fen(), LABEL_NODES)))
        except Exception:
            true.append(None)
    return dict(size=size, ply=ag.ply, moves=[m.uci() for m in legal], V=V, R=R, lin=lin,
                top=np.arange(nb) < top_n, pool_lse=float(m_ + math.log(np.exp(plin - m_).sum())),
                pool_min=float(plin.min()), pool_k=len(plin),
                ku=np.array([ru[m][0] for m in legal], np.int16), hu=np.array([ru[m][1] for m in legal], np.int16),
                nu=len(uni), kk=kk, hk=hk, k200=k2, h200=h2,
                piece=np.array([ptype(view[m.from_square]) for m in legal], np.int8),
                took=np.array([ptype(view[m.to_square]) for m in legal], np.int8),
                true=true, view=view)


def main():
    lst, outdir, shard, nsh = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    every = int(sys.argv[5]) if len(sys.argv) > 5 and sys.argv[5].isdigit() and 1 <= int(sys.argv[5]) <= 10 else 2
    os.makedirs(outdir, exist_ok=True)
    items = [json.loads(line) for line in open(lst)][shard::nsh]
    rows, t0 = [], time.time()
    done = {f for f in os.listdir(outdir) if f.startswith(f's{shard}_')}
    bad_path, cur_path = (os.path.join(outdir, f's{shard}.{x}') for x in ('bad', 'cur'))
    bad = {int(x) for x in open(bad_path).read().split()} if os.path.exists(bad_path) else set()
    npos = 0
    test_ids = set(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'move_test_ids.txt')).read().split())
    for n, it in enumerate(items):
        if f's{shard}_{n // CHUNK}.pkl' in done:
            continue
        with open(cur_path, 'w') as f:
            f.write(str(n))
        g = json.load(open(it['path']))
        side = chess.WHITE if it['side'] == 'w' else chess.BLACK
        moves = [f['move'] for f in g['frames'][1:]]
        if g['id'] in test_ids:
            moves = []   # our v11-v16 test games stay out of training (ADR 0071)
        if n in bad:
            print('SKIP', n, g['id'], it['side'], file=sys.stderr, flush=True)
            moves = []
        b = FowBoard()
        ag = REGISTRY[AGENT](side, 180.0, 2.0, 0)
        ag.diag = False
        if moves:
            if ag._engine_thread is not None:
                ag._engine_thread.join(timeout=30)
                ag.engine = ag._engine_ready
                ag._engine_thread = None
        eng = ag.engine
        own = 0
        try:
            for i, u in enumerate(moves[:MAX_PLY]):
                view = observation(b, side)
                ag.observe(view)
                m = chess.Move.from_uci(u)
                if b.turn == side:
                    own += 1
                    book_open = ag.book is not None and ag.book.open
                    if (i >= 6 and own % every == 0 and ag.enum.size > 1 and not ag.failed and not book_open
                            and eng is not None):
                        ts = time.time()
                        r = position(ag, b, view, side, eng)
                        if r is not None:
                            r.update(id=g['id'], side=it['side'], gply=i, played=u, elo=it.get('elo_opp'),
                                     opp=it.get('opp', ''), src=it.get('src', ''), tier=it.get('tier', ''),
                                     secs=round(time.time() - ts, 1))
                            rows.append(r); npos += 1
                    ag.record(m)
                    if ag.book is not None:
                        ag.book.played_move(m)
                b.push(m)
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException as e:  # keep going; note the game (BaseException: pyo3 PanicException)
            print('ERR', g['id'], repr(e), file=sys.stderr, flush=True)
        finally:
            try:
                if ag.engine is not None:
                    ag.engine.close()
            except Exception:
                pass
        if (n + 1) % CHUNK == 0 or n + 1 == len(items):
            with open(os.path.join(outdir, f's{shard}_{n // CHUNK}.pkl'), 'wb') as f:
                pickle.dump(rows, f)
            rows = []
            print(f'{n + 1}/{len(items)} game-sides, {npos} positions, {time.time() - t0:.0f}s',
                  file=sys.stderr, flush=True)


if __name__ == '__main__':
    main()

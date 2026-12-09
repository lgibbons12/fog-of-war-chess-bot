"""Board-count x scoring-rule grid data (ADR 0072). Same interface as gen.py / gen_moves.py, so
gen_boot.py / azure_gen.py can run it (--script gen_grid.py --engine).

Replays game sides through v16 (`msf_om2tg`, same decisions as the live msf_om2tg_rust) and, at the
listed plies only, stores one big board set per position so that every smaller set the bot could use
is a subset of it:

- |P| <= ALL_MAX: every board of P (model rank = linear order; uniform order = a seeded permutation);
- otherwise: the linear model's top TOP boards (in order) + UNI uniform draws from P (draw order kept;
  a draw may coincide with a top board, then it shares that board's row).

Per board: V float16 [nb, M] (the bot's own `_value`, Stockfish 500 nodes, NaN if not pseudo-legal),
R int16 raw cp, lin (linear score), mrank (model rank or -1), urank (uniform draw order or -1),
tb (seconds spent scoring that board's moves, for time-per-move estimates). Plus everything
gen_moves.py stores (pool_lse/min/k over the linear top 1,000, king/hang counts on 512 uniform + model
top 2,000 / 200 boards, moved / captured piece, true-board labels at 20,000 nodes), so
bot/move_features.featurize and the hand rules run unchanged on any subset.

Usage: gen_grid.py LIST OUTDIR shard nshards [unused]
LIST: jsonl of {path, side, plies: [game ply indices, 0-based into frames[1:]], id, ...meta}.
Writes OUTDIR/s<shard>_<n>.pkl after every game side.
"""
import json
import os
import pickle
import random
import sys
import time
import zlib

import chess
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from referee import FowBoard, observation  # noqa: E402
from bot.agents import REGISTRY  # noqa: E402
from bot.agents.misty_sf_agent import SAFETY_BOARDS, stockfish_ok, _fow_board  # noqa: E402
from bot.opp_model import move_table  # noqa: E402
from scripts.opp_model.gen_moves import lin_of, ptype  # noqa: E402

AGENT = os.environ.get('FOW_AGENT', 'msf_om2tg')
TOP = int(os.environ.get('GRID_TOP', '512'))
UNI = int(os.environ.get('GRID_UNI', '160'))
ALL_MAX = TOP + 128
LABEL_NODES = int(os.environ.get('FOW_LABEL_NODES', '20000'))
SF_NODES = 500


def position(ag, b, view, side, eng, key):
    legal = ag.tracker.legal_moves()
    if len(legal) < 2:
        return None
    size = ag.enum.size
    table = move_table(ag._om_w, ag.tracker.current, ag._om_mem, side, ag.ply)
    rng = random.Random(zlib.crc32(key.encode()))
    t0 = time.time()
    ps = ag.enum._pstate
    if size <= ALL_MAX:
        idx, plin, _ = ps.score_top_k(table, size, 60.0)
        fens = list(ps.get_by_index(list(idx)))
        mrank = list(range(len(fens)))
        perm = list(range(len(fens)))
        rng.shuffle(perm)
        urank = [0] * len(fens)
        for o, i in enumerate(perm):
            urank[i] = o
        pool = np.asarray(plin[:1000], np.float64)
    else:
        idx, plin, _ = ps.score_top_k(table, min(1000, size), 60.0)
        pool = np.asarray(plin, np.float64)
        fens = list(ps.get_by_index(list(idx[:TOP])))
        mrank = list(range(len(fens)))
        urank = [-1] * len(fens)
        where = {f: i for i, f in enumerate(fens)}
        seen = set()
        o = 0
        for f in ag.enum.sample_root_fens(n=UNI, rng=rng):
            if f in seen:
                continue
            seen.add(f)
            if f in where:
                urank[where[f]] = o
            else:
                where[f] = len(fens)
                fens.append(f); mrank.append(-1); urank.append(o)
            o += 1
    boards = [_fow_board(f) for f in fens]
    keep = [i for i, x in enumerate(boards) if x.turn == side]
    boards = [boards[i] for i in keep]
    mrank = [mrank[i] for i in keep]
    urank = [urank[i] for i in keep]
    if not boards:
        return None
    t_sel = time.time() - t0
    nb, nm = len(boards), len(legal)
    # score boards in the order the nested sets need them (model 64, uni 32, model 160, ...), so the
    # per-board times reflect a cache that has seen only the smaller sets' boards
    def order_key(i):
        m, u = mrank[i], urank[i]
        stage = min(x for x in [
            0 if 0 <= m < 64 else 9, 0 if 0 <= u < 32 else 9, 1 if 0 <= m < 160 else 9,
            2 if 0 <= m < 320 else 9, 2 if 0 <= u < 64 else 9, 3])
        return (stage, m if m >= 0 else 10 ** 6 + u)
    V = np.full((nb, nm), np.nan, np.float16)
    R = np.zeros((nb, nm), np.int16)
    tb = np.zeros(nb, np.float32)
    cache = {}
    for i in sorted(range(nb), key=order_key):
        ts = time.perf_counter()
        bb = boards[i]
        for j, mv in enumerate(legal):
            v = ag._value(bb, mv, SF_NODES, cache)
            if v is not None:
                V[i, j] = v
                R[i, j] = int(max(-32000, min(32000, ag._raw)))
        tb[i] = time.perf_counter() - ts
    lin = np.array([lin_of(x, table) for x in boards], np.float32)
    uni = ag._boards(SAFETY_BOARDS)
    ru = ag._risk_many(uni, legal)
    kk = hk = k2 = h2 = np.zeros(nm, np.int16)
    if size > SAFETY_BOARDS:
        kidx, _, _ = ps.score_top_k(table, min(2000, size), 60.0)
        kb = [_fow_board(f) for f in ps.get_by_index(list(kidx))]
        kb = [x for x in kb if x.turn == side]
        rk = ag._risk_many(kb, legal)
        rk2 = ag._risk_many(kb[:200], legal)
        kk = np.array([rk[m][0] for m in legal], np.int16); hk = np.array([rk[m][1] for m in legal], np.int16)
        k2 = np.array([rk2[m][0] for m in legal], np.int16); h2 = np.array([rk2[m][1] for m in legal], np.int16)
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
    tfen = truth.board_fen()
    m_ = pool.max()
    return dict(size=size, ply=ag.ply, moves=[m.uci() for m in legal], V=V, R=R, lin=lin,
                mrank=np.array(mrank, np.int16), urank=np.array(urank, np.int16), tb=tb, t_sel=t_sel,
                is_true=np.array([x.board_fen() == tfen for x in boards]),
                pool_lse=float(m_ + np.log(np.exp(pool - m_).sum())), pool_min=float(pool.min()), pool_k=len(pool),
                ku=np.array([ru[m][0] for m in legal], np.int16), hu=np.array([ru[m][1] for m in legal], np.int16),
                nu=len(uni), kk=kk, hk=hk, k200=k2, h200=h2,
                piece=np.array([ptype(view[m.from_square]) for m in legal], np.int8),
                took=np.array([ptype(view[m.to_square]) for m in legal], np.int8),
                true=true, view=view)


def main():
    lst, outdir, shard, nsh = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    os.makedirs(outdir, exist_ok=True)
    items = [json.loads(line) for line in open(lst)][shard::nsh]
    done = {f for f in os.listdir(outdir) if f.startswith(f's{shard}_')}
    bad_path, cur_path = (os.path.join(outdir, f's{shard}.{x}') for x in ('bad', 'cur'))
    bad = {int(x) for x in open(bad_path).read().split()} if os.path.exists(bad_path) else set()
    t0, npos = time.time(), 0
    for n, it in enumerate(items):
        if f's{shard}_{n}.pkl' in done:
            continue
        with open(cur_path, 'w') as f:
            f.write(str(n))
        rows = []
        g = json.load(open(it['path']))
        side = chess.WHITE if it['side'] == 'w' else chess.BLACK
        moves = [f['move'] for f in g['frames'][1:]]
        want = set(it['plies'])
        if n in bad:
            print('SKIP', n, g['id'], it['side'], file=sys.stderr, flush=True)
            want = set()
        b = FowBoard()
        ag = REGISTRY[AGENT](side, 180.0, 2.0, 0)
        ag.diag = False
        if ag._engine_thread is not None:
            ag._engine_thread.join(timeout=30)
            ag.engine = ag._engine_ready
            ag._engine_thread = None
        eng = ag.engine
        try:
            for i, u in enumerate(moves):
                if not want or i > max(want):
                    break
                view = observation(b, side)
                ag.observe(view)
                m = chess.Move.from_uci(u)
                if b.turn == side:
                    if (i in want and ag.enum.size >= 1 and not ag.failed and eng is not None
                            and not (ag.book is not None and ag.book.open)):
                        ts = time.time()
                        r = position(ag, b, view, side, eng, f"{g['id']}:{it['side']}:{i}")
                        if r is not None:
                            r.update(id=g['id'], side=it['side'], gply=i, played=u,
                                     **{k: v for k, v in it.items() if k not in ('path', 'side', 'plies', 'id')},
                                     secs=round(time.time() - ts, 1))
                            rows.append(r); npos += 1
                    ag.record(m)
                    if ag.book is not None:
                        ag.book.played_move(m)
                b.push(m)
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException as e:
            print('ERR', g['id'], repr(e), file=sys.stderr, flush=True)
        finally:
            try:
                if ag.engine is not None:
                    ag.engine.close()
            except Exception:
                pass
        with open(os.path.join(outdir, f's{shard}_{n}.pkl'), 'wb') as f:
            pickle.dump(rows, f)
        print(f'{n + 1}/{len(items)} game-sides, {npos} positions, {time.time() - t0:.0f}s', file=sys.stderr, flush=True)


if __name__ == '__main__':
    main()

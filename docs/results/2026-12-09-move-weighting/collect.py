"""Collect everything the move-weighting variants need, once per position (ADR 0070).

At each item ply we replay v15 (`msf_om2t`) to that point, then store:
- the linear model's top-1,000 pool (scores) and the net's scores on it; the true board's pool index;
- 64 uniform boards from P with their linear scores (tail-mass estimate for calibration and
  importance weights);
- a Stockfish value matrix (same `_value` as the bot, 500 nodes) for every legal move on the board set
  S = linear top 96 + net top 64 + the 64 uniform (deduplicated);
- per move, on the king-check boards (512 uniform + model top 2,000): king-capturable and
  piece-hangs flags, as counts (uniform part) and probability-weighted shares (model part);
- every legal move judged on the TRUE board (king capturable, Stockfish 100k nodes);
- v15's own choice at that ply (full `_select`, for a sanity check of the offline re-implementation).

Usage: collect.py items.jsonl OUT shard nshards [nn.json]
"""
import sys, json, random, zlib, time, math, os
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../..'))
sys.path.insert(0, REPO)
import numpy as np
import chess, chess.engine
from referee import FowBoard, observation
from bot.agents import REGISTRY
from bot.agents.misty_sf_agent import FowRulesBoard, SAFETY_BOARDS
from bot.opp_model import move_table
from bot.opp_nn import OppNN

SF = os.path.join(REPO, 'bot/engine_bin/stockfish-linux-x86-64-universal')
path, out, shard, n = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
nn = OppNN.load(sys.argv[5] if len(sys.argv) > 5 else None)
rows = [json.loads(l) for l in open(path)][shard::n]
eng = chess.engine.SimpleEngine.popen_uci(SF)
CODE = {None: 0}
for c, pt in enumerate('PNBRQK'):
    CODE[pt] = c + 1
    CODE[pt.lower()] = c + 7


def lin_of(board, table):
    s = 0.0
    for sq in range(64):
        p = board.piece_at(sq)
        if p is not None:
            s += table[sq * 13 + CODE[p.symbol()]]
    return s


def true_eval(b, m, side):
    a = b.copy(stack=False); a.push(m)
    k = a.king(side)
    if k is None or a.is_attacked_by(not side, k):
        return -10000
    if a.king(not side) is None:
        return 10000
    try:
        info = eng.analyse(a, chess.engine.Limit(nodes=100000))
        return info['score'].pov(side).score(mate_score=10000)
    except Exception:
        return None


def flags(ag, boards, m):
    """Per board: 0 ok, 1 king capturable, 2 moved piece hangs, None not pseudo-legal."""
    out = []
    for b in boards:
        if not b.is_pseudo_legal(m):
            out.append(None); continue
        kb, hg = ag._risk([b], m)
        out.append(1 if kb else (2 if hg else 0))
    return out


with open(out, 'a') as f:
    for g in rows:
        side = chess.WHITE if g['side'] == 'w' else chess.BLACK
        moves = g['moves'].split()
        want = set(g['plies'])
        b = FowBoard()
        ag = REGISTRY['msf_om2t'](side, 180.0, 2.0, 0); ag.diag = False
        try:
            for i, u in enumerate(moves):
                ag.observe(observation(b, side))
                m = chess.Move.from_uci(u)
                if b.turn == side and i in want:
                    t0 = time.perf_counter()
                    truth = b.copy(stack=False)
                    tfen = truth.board_fen()
                    res = dict(id=g['id'], side=g['side'], ply=i, kind=g['kinds'][str(i)], bad=g['bads'][str(i)],
                               played=u, P=ag.enum.size)
                    legal = ag.tracker.legal_moves()
                    res['moves'] = [x.uci() for x in legal]
                    # v15's own choice (book / convert / scored, full pipeline)
                    ag.sample_rng = random.Random(zlib.crc32(f"{g['id']}:{i}".encode()))
                    if ag.book is not None:
                        pm = ag.book.played_move; ag.book.played_move = lambda mv: None
                    before = dict(ag.counts)
                    ch = ag._select(120.0)
                    if ag.book is not None:
                        ag.book.played_move = pm
                    res['v15'] = ch.uci(); res['v15_how'] = [k for k in ag.counts if ag.counts[k] != before.get(k, 0)]
                    res['v15_stats'] = {k: v for k, v in ag.stats.items() if k in ('soft_veto', 'om')}
                    size = ag.enum.size
                    table = move_table(ag._om_w, ag.tracker.current, ag._om_mem, side, ag.ply)
                    rng = random.Random(zlib.crc32(f"u:{g['id']}:{i}".encode()))
                    # pool
                    if size > 96:
                        idx, lin, _ = ag.enum._pstate.score_top_k(table, min(1000, size), 60.0)
                        pool_f = list(ag.enum._pstate.get_by_index(list(idx)))
                        lin = [float(x) for x in lin]
                    else:
                        pool_f = list(ag.enum.sample_root_fens(n=size, rng=rng))
                        tmp = [lin_of(FowRulesBoard(x), table) for x in pool_f]
                        o = sorted(range(len(pool_f)), key=lambda j: -tmp[j])
                        pool_f = [pool_f[j] for j in o]; lin = [tmp[j] for j in o]
                    pool_b = [FowRulesBoard(x) for x in pool_f]
                    res['lin'] = [round(x, 4) for x in lin]
                    res['tidx'] = next((j for j, x in enumerate(pool_b) if x.board_fen() == tfen), -1)
                    res['tlin'] = round(lin_of(truth, table), 4)
                    try:
                        nns = nn.scores(pool_b, np.array(lin), ag.tracker.current, ag._om_mem, side, ag.ply, size)
                        res['nn'] = [round(float(x), 4) for x in nns]
                    except Exception as e:
                        res['nn'] = None; res['nn_err'] = repr(e)
                    # uniform
                    uni_f = []
                    seen = set()
                    for x in ag.enum.sample_root_fens(n=64, rng=rng):
                        if x not in seen:
                            seen.add(x); uni_f.append(x)
                    uni_b = [FowRulesBoard(x) for x in uni_f]
                    res['ulin'] = [round(lin_of(x, table), 4) for x in uni_b]
                    res['uni_true'] = [x.board_fen() == tfen for x in uni_b]
                    # board set S
                    order = []
                    def addb(bb, tag):
                        key = bb.board_fen()
                        for e in order:
                            if e[0] == key:
                                e[2].add(tag); return
                        order.append([key, bb, {tag}])
                    for j, bb in enumerate(pool_b[:96]):
                        addb(bb, f'l{j}')
                    if res['nn'] is not None:
                        top = sorted(range(len(pool_b)), key=lambda j: -res['nn'][j])[:64]
                        for r_, j in enumerate(top):
                            addb(pool_b[j], f'n{r_}')
                    for j, bb in enumerate(uni_b):
                        addb(bb, f'u{j}')
                    S = [e[1] for e in order]
                    res['S_tags'] = [sorted(e[2]) for e in order]
                    res['S_lin'] = [round(lin_of(bb, table), 4) for bb in S]
                    res['S_true'] = [e[0] == tfen for e in order]
                    cache = {}
                    V, RAW = [], []
                    for bb in S:
                        row, raw = [], []
                        for mm in legal:
                            v = ag._value(bb, mm, 500, cache)
                            row.append(None if v is None else round(v, 4)); raw.append(round(ag._raw, 1))
                        V.append(row); RAW.append(raw)
                    res['V'] = V; res['RAW'] = RAW
                    # king-check boards
                    wide_u = ag._boards(SAFETY_BOARDS)
                    k = min(2000, size)
                    if size > SAFETY_BOARDS:
                        kidx, klin, _ = ag.enum._pstate.score_top_k(table, k, 60.0)
                        kb = [FowRulesBoard(x) for x in ag.enum._pstate.get_by_index(list(kidx))]
                        klin = np.array([float(x) for x in klin])
                    else:
                        kb, klin = [], np.zeros(0)
                    kw = np.exp(klin - klin.max()) if len(klin) else klin
                    uset = {x.fen() for x in wide_u}
                    extra = [j for j, x in enumerate(kb) if x.fen() not in uset]
                    res['nwide'] = len(wide_u) + len(extra)
                    risk = {}
                    for mm in legal:
                        fu = flags(ag, wide_u, mm)
                        fk = flags(ag, kb, mm) if kb else []
                        ku = sum(1 for x in fu if x == 1); hu = sum(1 for x in fu if x == 2)
                        kx = sum(1 for j in extra if fk[j] == 1)
                        if len(kb):
                            valid = np.array([x is not None for x in fk]); kf = np.array([x == 1 for x in fk]); hf = np.array([x == 2 for x in fk])
                            wsum = (kw * valid).sum() or 1.0
                            km, hm = float((kw * kf).sum() / wsum), float((kw * hf).sum() / wsum)
                            hk = int(hf.sum())
                        else:
                            km = hm = 0.0; hk = 0
                        risk[mm.uci()] = dict(ku=ku, hu=hu, kx=kx, km=round(km, 4), hm=round(hm, 4), hk=hk, nu=len(wide_u), nk=len(kb))
                    res['risk'] = risk
                    res['true'] = {mm.uci(): true_eval(truth, mm, side) for mm in legal}
                    res['t'] = round(time.perf_counter() - t0, 1)
                    f.write(json.dumps(res) + '\n'); f.flush()
                    ag.record(m)
                    if ag.book is not None:
                        ag.book.played_move(m)
                elif b.turn == side:
                    ag.record(m)
                    if ag.book is not None:
                        ag.book.played_move(m)
                b.push(m)
                if i >= max(want):
                    break
        except Exception as e:
            import traceback
            f.write(json.dumps(dict(id=g['id'], error=repr(e), tb=traceback.format_exc()[-800:])) + '\n'); f.flush()
eng.quit()

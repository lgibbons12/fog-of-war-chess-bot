"""msf_om1 vs msf_cd_bc decision diagnosis on replayed games with known true boards.
At every one of our moves: belief size, whether the true board is in P / in each bot's Stockfish boards,
king-square coverage, each bot's choice, and both choices judged on the TRUE board (king capturable,
Stockfish eval with the enemy to move).
Usage: v14diag.py games.jsonl OUT shard nshards [model.json] [nn.json]  (v14 = msf_om2 + castling fix, with and without om_nn)
games.jsonl rows: {"id":..., "side":"w"|"b", "moves":"uci uci ...", "plies":[optional subset]}"""
import sys, json, random, zlib, time
sys.path.insert(0, '/root/work/repo')
import chess, chess.engine
from referee import FowBoard, observation
from bot.agents import REGISTRY

SF = '/root/work/repo/bot/engine_bin/stockfish-linux-x86-64-universal'
path, out, shard, n = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
model_path = sys.argv[5] if len(sys.argv) > 5 else None
nn_path = sys.argv[6] if len(sys.argv) > 6 else None
rows = [json.loads(l) for l in open(path)][shard::n]
VARIANTS = {'v14': (True, 64, 2000, 4.0, 0.0, False, False), 'v14nn': (True, 64, 2000, 4.0, 0.0, False, True)}
eng = chess.engine.SimpleEngine.popen_uci(SF)


def true_eval(b, m, side):
    a = b.copy(stack=False); a.push(m)
    k = a.king(side)
    if k is None or a.is_attacked_by(not side, k):
        return 'kingcap', -10000
    if a.king(not side) is None:
        return 'win', 10000
    try:
        info = eng.analyse(a, chess.engine.Limit(nodes=200000))
        sc = info['score'].pov(side).score(mate_score=10000)
    except Exception:
        sc = None
    return 'ok', sc


def kings(boards, side):
    return len({bb.king(not side) for bb in boards})


with open(out, 'a') as f:
    for g in rows:
        side = chess.WHITE if g['side'] == 'w' else chess.BLACK
        moves = g['moves'].split()
        want = set(g.get('plies') or [])
        plies_kind = g.get('kinds', {}); plies_bad = g.get('bads', {})
        plies_kind = {int(k): v for k, v in plies_kind.items()}; plies_bad = {int(k): v for k, v in plies_bad.items()}
        b = FowBoard()
        ag = REGISTRY['msf_om3'](side, 180.0, 2.0, 0); ag.diag = False
        if model_path:
            from bot import opp_model
            ag._om_w = opp_model.OppModel.load(model_path).w if hasattr(opp_model.OppModel, 'load') else ag._om_w
        w = ag._om_w
        nnw = ag._om_nn
        if nn_path:
            from bot.opp_nn import OppNN
            nnw = OppNN.load(nn_path)
        cap = {}
        orig_om, orig_b = ag._om_boards, ag._boards
        def om_boards(nb, deadline=None):
            r = orig_om(nb, deadline); cap['score'] = r; return r
        def boards(nb):
            r = orig_b(nb)
            if nb == ag.sf_boards: cap['score'] = r
            else: cap['wide'] = r
            return r
        ag._om_boards, ag._boards = om_boards, boards
        try:
            for i, u in enumerate(moves):
                ag.observe(observation(b, side))
                m = chess.Move.from_uci(u)
                if b.turn == side and (not want or i in want):
                    truth = b.copy(stack=False)
                    tfen = truth.board_fen()
                    res = {'id': g['id'], 'side': g['side'], 'ply': i, 'P': ag.enum.size,
                           'kind': plies_kind.get(i), 'bad': plies_bad.get(i)}
                    for name, (use, top, okk, soft, mg, vis, nn) in VARIANTS.items():
                        ag._om_w = w if use else None; ag.om_top, ag.om_king, ag.veto_soft, ag.veto_margin = top, okk, soft, mg; ag.veto_visible = vis; ag._om_nn = nnw if nn else None; cap.clear()
                        ag.sample_rng = random.Random(zlib.crc32(f"{g['id']}:{i}".encode()))
                        before = dict(ag.counts)
                        if ag.book is not None:
                            pm = ag.book.played_move; ag.book.played_move = lambda mv: None
                        t = time.perf_counter(); ch = ag._select(120.0); dt = time.perf_counter() - t
                        if ag.book is not None:
                            ag.book.played_move = pm
                        how = [k for k in ag.counts if ag.counts[k] != before.get(k, 0)]
                        sb = cap.get('score') or []
                        kind, sc = true_eval(truth, ch, side)
                        res[name] = dict(move=ch.uci(), t=round(dt, 2), nb=len(sb),
                                         true_in=any(x.board_fen() == tfen for x in sb),
                                         kings=kings(sb, side) if sb else 0,
                                         true_king_in=any(x.king(not side) == truth.king(not side) for x in sb),
                                         res=kind, sf=sc, how=how, okb=ag.stats.get('om_king'), sv=ag.stats.get('soft_veto'))
                    ag._om_w = w; ag.om_top, ag.om_king, ag.veto_soft, ag.veto_margin = 64, 0, 0.0, 0.0
                    f.write(json.dumps(res) + '\n'); f.flush()
                    ag.record(m)
                    if ag.book is not None:
                        ag.book.played_move(m)
                elif b.turn == side:
                    ag.record(m)
                    if ag.book is not None:
                        ag.book.played_move(m)
                b.push(m)
        except Exception as e:
            f.write(json.dumps(dict(id=g['id'], error=repr(e))) + '\n'); f.flush()
eng.quit()

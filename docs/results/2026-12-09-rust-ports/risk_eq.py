"""Rust king_hang_table vs Python MistySfAgent._risk on replayed belief boards, every legal move."""
import sys, chess, json, random, time
sys.path.insert(0,'/home/user/fow-port')
from referee import FowBoard, observation
from bot.agents import REGISTRY
sys.path.insert(0,'/home/user/fow-port/bot/vendor'); import fow_rust
games = sys.argv[1].split(',')
tot = mism = pairs = 0; tp = tr = 0.0
rows = {}
for l in open('/tmp/bs/v13games.txt'):
    p=l.rstrip('\n').split('|'); rows[p[0]] = p
for gid in games:
    p = rows[gid]; side = chess.WHITE if p[3]=='w' else chess.BLACK
    b = FowBoard(); ag = REGISTRY['msf_om2tg'](side,180.0,2.0,0); ag.diag=False
    for i,u in enumerate(p[5].split()):
        ag.observe(observation(b,side)); m = chess.Move.from_uci(u)
        if b.turn == side:
            if ag.enum.size > 1:
                boards = ag._om_king_boards(ag._boards(512))
                moves = ag.tracker.legal_moves()
                # include castling-ish and promotion moves on the boards, plus every pseudo-legal move of a few boards
                extra = set()
                for bb in boards[:20]:
                    extra.update(bb.generate_pseudo_legal_moves())
                moves = list(dict.fromkeys(list(moves) + sorted(extra, key=lambda x: x.uci())))
                t = time.perf_counter(); py = {mv: ag._risk(boards, mv) for mv in moves}; tp += time.perf_counter()-t
                t = time.perf_counter()
                rs = fow_rust.king_hang_table([x._fen for x in boards], [(mv.from_square, mv.to_square, mv.promotion or 0) for mv in moves], side == chess.WHITE)
                tr += time.perf_counter()-t
                for mv, r in zip(moves, rs):
                    pairs += 1
                    if tuple(r) != py[mv]:
                        mism += 1
                        if mism <= 10: print('MISMATCH', gid, i, mv.uci(), py[mv], tuple(r), flush=True)
                tot += len(boards) * len(moves)
            ag.record(m)
        b.push(m)
    print(gid, 'pairs', pairs, 'board-moves', tot, 'mismatches', mism, 'python s', round(tp,1), 'rust s', round(tr,2), flush=True)

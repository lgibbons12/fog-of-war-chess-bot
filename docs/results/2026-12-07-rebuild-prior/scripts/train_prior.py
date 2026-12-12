"""Count where each enemy piece stands while hidden from its opponent, in fitting arena games.

usage: train_prior.py OUT.json [HIDDEN_ONLY=1]
Split: harness.arena_data.split_by_time (oldest 80% of public games fit; newest 20% + all NeuMan games held out).
Table: counts[bucket][origin][type][square], square mirrored so the counted piece's side is always "White".
origin = the piece's type at the start of the game (P,N,B,R,Q,K); type = its type now (pawns may promote).
"""
import sys, json
from multiprocessing import Pool
sys.path.insert(0, "/home/user/fog-of-war-chess-bot")
import chess
from referee import observation
from harness.arena_data import load_replays, split_by_time, iter_positions
EDGES = [6, 12, 20, 30, 45, 65, 95, 140, 10**9]
TYPES = "PNBRQK"

def bucket(ply):
    for i, e in enumerate(EDGES):
        if ply < e: return i

def run(args):
    moves, hidden_only = args
    from harness.arena_data import Game
    c = [[[[0]*64 for _ in TYPES] for _ in TYPES] for _ in EDGES]
    board = chess.Board()
    from referee import FowBoard
    board = FowBoard()
    origin = {sq: TYPES.index(board.piece_at(sq).symbol().upper()) for sq in chess.SQUARES if board.piece_at(sq)}
    for ply, uci in enumerate(moves):
        b = bucket(ply)
        obs = {chess.WHITE: observation(board, chess.WHITE), chess.BLACK: observation(board, chess.BLACK)} if hidden_only else None
        for sq, pc in board.piece_map().items():
            if hidden_only and obs[not pc.color][sq] != "?": continue
            rel = sq if pc.color == chess.WHITE else chess.square_mirror(sq)
            c[b][origin[sq]][pc.piece_type - 1][rel] += 1
        mv = chess.Move.from_uci(uci)
        # move origins
        if board.is_castling(mv):
            rank = chess.square_rank(mv.from_square)
            kingside = chess.square_file(mv.to_square) > 4 if board.piece_type_at(mv.to_square) != chess.ROOK else chess.square_file(mv.to_square) == 7
            rf, rt = (7, 5) if chess.square_file(mv.to_square) >= 6 or chess.square_file(mv.to_square) == 7 else (0, 3)
            kf = 6 if rf == 7 else 2
            o_k = origin.pop(mv.from_square); o_r = origin.pop(chess.square(rf, rank))
            origin[chess.square(kf, rank)] = o_k; origin[chess.square(rt, rank)] = o_r
        else:
            if board.is_en_passant(mv):
                origin.pop(chess.square(chess.square_file(mv.to_square), chess.square_rank(mv.from_square)), None)
            origin.pop(mv.to_square, None)
            origin[mv.to_square] = origin.pop(mv.from_square)
        board.push(mv)
        assert set(origin) == set(board.piece_map()), (ply, uci)
    return c

if __name__ == "__main__":
    out = sys.argv[1]; hidden_only = len(sys.argv) < 3 or sys.argv[2] == "1"
    games, skipped = load_replays("/tmp/arena/data/arena")
    fit, held = split_by_time(games)
    print(len(games), "games", len(skipped), "skipped;", len(fit), "fit", len(held), "held out", file=sys.stderr)
    tot = [[[[0]*64 for _ in TYPES] for _ in TYPES] for _ in EDGES]
    with Pool(4) as p:
        for i, c in enumerate(p.imap_unordered(run, [(g.moves, hidden_only) for g in fit], chunksize=20)):
            for b in range(len(EDGES)):
                for o in range(6):
                    for t in range(6):
                        row, add = tot[b][o][t], c[b][o][t]
                        for s in range(64): row[s] += add[s]
            if i % 2000 == 0: print(i, file=sys.stderr)
    json.dump(dict(edges=EDGES, types=TYPES, hidden_only=hidden_only, fit_games=len(fit),
                   fit_ids=sorted(g.id for g in fit), counts=tot), open(out, "w"))

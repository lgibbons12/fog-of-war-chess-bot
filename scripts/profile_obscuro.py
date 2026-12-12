"""Profile the obscuro agent's moves against baseline (dev only, not submitted)."""
from __future__ import annotations
import cProfile, pstats, sys, time, random
import chess
from referee import FowBoard, fow_moves, observation
from bot.agents import REGISTRY

def main(agent="obscuro", opp="baseline", plies=60, seed=1):
    board = FowBoard()
    bots = [REGISTRY[agent](chess.WHITE, 180, 2, seed), REGISTRY[opp](chess.BLACK, 180, 2, seed)]
    clocks = [180.0, 180.0]
    prof = cProfile.Profile() if len(sys.argv) > 2 else None
    for p in range(plies):
        for i, side in enumerate((chess.WHITE, chess.BLACK)):
            t = time.perf_counter()
            if i == 0 and prof: prof.enable()
            bots[i].observe(observation(board, side))
            if i == 0 and prof: prof.disable()
            if i == 0 and p % 2 == 1: print(f"  observe ply {p}: {time.perf_counter()-t:.2f}s", file=sys.stderr)
        i = 0 if board.turn else 1
        t = time.perf_counter()
        if i == 0 and prof: prof.enable()
        mv = bots[i].choose_move(clocks[i])
        if i == 0 and prof: prof.disable()
        clocks[i] += 2 - (time.perf_counter() - t)
        board.push(mv)
        if board.king(chess.WHITE) is None or board.king(chess.BLACK) is None: break
    if prof: pstats.Stats(prof).sort_stats("cumulative").print_stats(45)

if __name__ == "__main__":
    main(*sys.argv[1:2])

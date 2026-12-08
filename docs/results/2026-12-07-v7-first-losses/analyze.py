"""Where were v7's first two arena losses decided, and what did v7 believe there?

Run from the repo root: ``PYTHONPATH=. python docs/results/2026-12-07-v7-first-losses/analyze.py``

Part 1 (true board, harness only): for each of our plies, which moves survive the
opponent's next reply. ``survives1``: the opponent can't take our king right away.
``survives2``: the opponent also has no move after which every reply of ours loses
the king (a forced king capture in one more move, "mate in 1" in FoW terms).

Part 2 (v7's beliefs): replay ``hybrid_all`` on our real observations, feeding the
real moves (as ``harness.replay_quiz`` does), and at the decisive plies count the
particles and Misty worlds that hold the real attacking pieces, and the move v7
picks now (seeds 0 and 1, full 180 s clock).
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path

import chess

from bot.agents import REGISTRY
from referee import FowBoard, fow_moves, observation, outcome

HERE = Path(__file__).parent
GAMES = {"1kxlrcov": chess.BLACK, "11k8pihf": chess.WHITE}
# The real attackers at the decisive plies (square -> piece symbol).
ATTACKERS = {"1kxlrcov": {9: {"f3": "Q", "c4": "B"}},
             "11k8pihf": {14: {"d6": "q"}, 16: {"d6": "q"}, 18: {"d6": "q"}}}
NO_REPS: Counter = Counter()


def king_capturable(board: FowBoard) -> bool:
    result = outcome(board, NO_REPS)
    return result is not None and result[1] == "King capturable"


def forced_king_capture(board: FowBoard) -> bool:
    """Opponent to move: is there a move after which every reply of ours loses the king?"""
    for move in fow_moves(board):
        board.push(move)
        try:
            if outcome(board, NO_REPS) is not None:
                continue
            replies = list(fow_moves(board))
            escaped = False
            for reply in replies:
                board.push(reply)
                escaped = not king_capturable(board)
                board.pop()
                if escaped:
                    break
            if replies and not escaped:
                return True
        finally:
            board.pop()
    return False


def true_board_report(game_id: str, side: chess.Color) -> None:
    frames = json.loads((HERE / f"{game_id}.json").read_text())["frames"]
    board = FowBoard()
    print(f"== {game_id} (we are {'White' if side else 'Black'})")
    for ply, frame in enumerate(frames[1:]):
        move = frame["move"]
        if board.turn == side:
            safe1, safe2 = [], []
            for candidate in fow_moves(board):
                board.push(candidate)
                if not king_capturable(board):
                    safe1.append(candidate.uci())
                    if not forced_king_capture(board):
                        safe2.append(candidate.uci())
                board.pop()
            obs = observation(board, side)
            hidden = [chess.square_name(s) + board.piece_at(s).symbol() for s in chess.SQUARES
                      if obs[s] == "?" and board.piece_at(s) and board.piece_at(s).color != side
                      and board.piece_at(s).piece_type != chess.PAWN]
            print(f"ply {ply} {move}: survives1={move in safe1} survives2={move in safe2} "
                  f"({len(safe2)} of {len(list(fow_moves(board)))} moves survive2); hidden: {' '.join(hidden)}")
        board.push_uci(move)


def belief_report(game_id: str, side: chess.Color, seed: int) -> None:
    frames = json.loads((HERE / f"{game_id}.json").read_text())["frames"]
    agent = REGISTRY["hybrid_all"](side, 180.0, 2.0, seed, strict=False)
    board = FowBoard()
    try:
        for ply in range(len(frames) - 1):
            agent.observe(frames[ply]["white" if side else "black"])
            real = chess.Move.from_uci(frames[ply + 1]["move"])
            if board.turn == side:
                want = ATTACKERS[game_id].get(ply)
                if want:
                    def has(b) -> bool:
                        return all((p := b.piece_at(chess.parse_square(s))) and p.symbol() == c
                                   for s, c in want.items())
                    parts = agent.particles.particles() if agent.particles else []
                    worlds = agent.belief.boards
                    choice = agent._select(180.0)
                    print(f"{game_id} seed {seed} ply {ply}: particles with {want}: "
                          f"{sum(has(p.board) for p in parts)}/{len(parts)} "
                          f"(weight {sum(p.weight for p in parts if has(p.board)):.3f}); "
                          f"Misty worlds: {sum(has(w) for w in worlds)}/{len(worlds)}; "
                          f"v7 picks {choice.uci()} (arena: {real.uci()})")
                else:
                    agent._select(180.0)
                agent.record(real)
            board.push(real)
    finally:
        agent.close()


if __name__ == "__main__":
    for gid, side in GAMES.items():
        true_board_report(gid, side)
    for gid, side in GAMES.items():
        for seed in (0, 1):
            belief_report(gid, side, seed)

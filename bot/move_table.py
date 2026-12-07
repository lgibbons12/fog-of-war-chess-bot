"""Experimental (Dec 7): opponent move model from arena move counts.

``MoveTableModel.weights(board, moves)`` = ``(count + alpha) ** tau`` where
``count`` is how often arena players (oldest 80% of public games) made that
move: same piece type, same from and to squares (mirrored so the mover is
White), in the same ply bucket. Used as the particle tracker's opponent model
(``OpponentModel`` protocol), so expansions favour moves real players make.

Invariants: weights are positive and finite; deterministic; reads only the
packaged table ``bot/data/move_table.json``.
"""
from __future__ import annotations

import json
from pathlib import Path

import chess

EDGES = (4, 8, 12, 20, 30, 50, 10**9)
PATH = Path(__file__).parent / "data" / "move_table.json"


def bucket(ply: int) -> int:
    for i, edge in enumerate(EDGES):
        if ply < edge:
            return i
    return len(EDGES) - 1


class MoveTableModel:
    """Arena move-frequency opponent model (see module docstring)."""

    _counts: dict | None = None

    def __init__(self, alpha: float = 1.0, tau: float = 0.5, path: Path = PATH):
        if MoveTableModel._counts is None:
            raw = json.loads(path.read_text())["counts"]
            table: dict[tuple, int] = {}
            for key, value in raw.items():
                b, t, f, to = (int(x) for x in key.split(","))
                table[(b, t, f, to)] = value
            MoveTableModel._counts = table
        self.counts = MoveTableModel._counts
        self.alpha = alpha
        self.tau = tau

    def weights(self, board, moves: list[chess.Move]) -> list[float]:
        ply = 2 * (board.fullmove_number - 1) + (0 if board.turn == chess.WHITE else 1)
        b = bucket(ply)
        black = board.turn == chess.BLACK
        out = []
        for move in moves:
            t = board.piece_type_at(move.from_square) or 0
            f, to = move.from_square, move.to_square
            if black:
                f, to = chess.square_mirror(f), chess.square_mirror(to)
            out.append((self.counts.get((b, t, f, to), 0) + self.alpha) ** self.tau)
        return out

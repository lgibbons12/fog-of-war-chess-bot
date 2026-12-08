"""Unit tests for bot.hidden_danger's probability table."""
from __future__ import annotations

import unittest
from dataclasses import dataclass

import chess

from bot.hidden_danger import hidden_danger, square_probabilities


@dataclass(frozen=True)
class _Hyp:
    types: frozenset
    squares: int


class _Tracker:
    """Minimal stand-in for PossibilityTracker: fixed hypotheses, nothing certainly occupied."""

    def __init__(self, hyps):
        self.hyps = hyps

    def pieces(self):
        return list(self.hyps)

    def certainly_occupied(self) -> int:
        return 0

    def possible_types_at(self, square: int) -> frozenset:
        found = set()
        for hyp in self.hyps:
            if hyp.squares & chess.BB_SQUARES[square]:
                found |= hyp.types
        return frozenset(found)


def _view(pieces: dict[int, str]) -> str:
    """Visible-empty board except ``pieces``; a1..h8 order."""
    cells = ["-"] * 64
    for square, char in pieces.items():
        cells[square] = char
    return "".join(cells)


class HiddenDangerTableTests(unittest.TestCase):
    def test_a_piece_of_several_attacking_types_counts_once(self):
        # Our undefended knight on d4 (we are White), our king on a1. One hidden enemy piece,
        # bishop or queen, on one of four '?' squares; only f6 (diagonal to d4) attacks it.
        # It is on f6 with probability 1/4, so the expected loss is 3 x 1/4, not 3 x 2/4.
        support = [chess.F6, chess.H8, chess.H1, chess.A8]
        view = _view({chess.D4: "N", chess.A1: "K", chess.F6: "?", chess.H8: "?",
                      chess.H1: "?", chess.A8: "?", chess.E5: "-"})
        bits = 0
        for square in support:
            bits |= chess.BB_SQUARES[square]
        tracker = _Tracker([_Hyp(frozenset({"B", "Q"}), bits)])
        table = square_probabilities(tracker)
        self.assertEqual(len(table[chess.F6]), 1)
        move = chess.Move(chess.A1, chess.B1)  # a quiet king move that leaves the knight as is
        loss = hidden_danger(view, move, chess.WHITE, tracker, table)
        self.assertAlmostEqual(loss, 3 * 0.25)


if __name__ == "__main__":
    unittest.main()

"""Move-choice priors (Step 4b Part A): deterministic log-scale scores of *our* candidate moves.

Interface (``docs/step-4b-move-prior.md`` Part A):

- ``prior.observe(obs)`` is called on every observation, in order, including
  several between our moves.
- ``prior.scores(rights, moves)`` returns one finite float per move, in the
  given order. Only differences between scores matter. ``rights`` is the
  tracker's castling-rights bitmask.

A prior sees only observation strings and castling rights (no information
leakage), and it draws no randomness.
"""
from __future__ import annotations

from typing import Callable

import chess

from bot.opponent_model import FEATURES, V2_WEIGHTS, features
from referee import FowBoard


def _distance(a: int, b: int) -> int:
    """Chebyshev (king-move) distance between two squares."""
    return max(abs(chess.square_file(a) - chess.square_file(b)), abs(chess.square_rank(a) - chess.square_rank(b)))


class FeaturePrior:
    """``scores = weights . features(guessed_board, move)``, the fitted arena feature model applied to our moves.

    The guessed board is built from the latest observation: visible pieces as
    observed, hidden squares empty, our side to move, and the enemy king on
    its last-seen square (its home square if never seen; if that square is now
    visible and empty, the nearest hidden square, ties broken by square index).

    Invariants: depends only on the observations passed to ``observe`` and the
    ``rights`` passed to ``scores``; deterministic; unknown feature names in
    ``weights`` raise ``KeyError``.
    """

    def __init__(self, side: chess.Color, weights: dict[str, float] | None = None):
        weights = V2_WEIGHTS if weights is None else weights
        unknown = set(weights) - set(FEATURES)
        if unknown:
            raise KeyError(f"unknown features: {sorted(unknown)}")
        self.side = side
        self.weights = [weights.get(name, 0.0) for name in FEATURES]
        self.enemy_king: int = chess.E8 if side == chess.WHITE else chess.E1
        self.current: str | None = None

    def observe(self, obs: str) -> None:
        """Remember the latest observation and the enemy king's last-seen square."""
        self.current = obs
        king = "k" if self.side == chess.WHITE else "K"
        if king in obs:
            self.enemy_king = obs.index(king)

    def guessed_board(self, rights: int) -> FowBoard:
        """Visible pieces, hidden squares empty, enemy king at its best-guess square; our turn."""
        obs = self.current
        if obs is None:
            raise RuntimeError("guessed_board called before any observation")
        board = FowBoard(None)
        for square, char in enumerate(obs):
            if char not in "?-":
                board.set_piece_at(square, chess.Piece.from_symbol(char))
        enemy = not self.side
        if board.king(enemy) is None:
            square = self.enemy_king
            if obs[square] != "?":
                hidden = [s for s, c in enumerate(obs) if c == "?"]
                square = min(hidden, key=lambda s: (_distance(s, self.enemy_king), s)) if hidden else square
            if board.piece_at(square) is None:
                board.set_piece_at(square, chess.Piece(chess.KING, enemy))
        board.turn = self.side
        board.castling_rights = rights
        return board

    def scores(self, rights: int, moves: list[chess.Move]) -> list[float]:
        """One score per move, in order: the weighted feature sum on the guessed board."""
        board = self.guessed_board(rights)
        return [sum(w * x for w, x in zip(self.weights, features(board, move)) if x) for move in moves]


# Factories called as ``PRIORS[name](side)``. JJ's transformer prior is added in Step 4b Part C.
PRIORS: dict[str, Callable[[chess.Color], object]] = {
    "features": FeaturePrior,
}

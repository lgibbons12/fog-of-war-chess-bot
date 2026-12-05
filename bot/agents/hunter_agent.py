"""Step 4 Part E: "hunter", a test opponent that plays like the fitted arena opponent model.

It never makes a known-losing move (same check as the safety agents). Among
the rest it picks the move with the highest ``V2_WEIGHTS`` score, computed on
its own guess at the board: visible pieces as observed, hidden squares empty,
and the enemy king on its last-seen square (or its home square if never seen;
the nearest hidden square if that square is now visible and empty).

It's a harness opponent for gates, not a submission candidate. It sees only
observations, like every agent.
"""
from __future__ import annotations

import chess

from bot.agent import NoLegalMoves
from bot.agents.safety_agent import MATERIAL_FIRST, SafetyAgent
from bot.opponent_model import FEATURES, V2_WEIGHTS, features
from bot.safety import apply_move, king_safety
from referee import FowBoard


def _distance(a: int, b: int) -> int:
    return max(abs(chess.square_file(a) - chess.square_file(b)), abs(chess.square_rank(a) - chess.square_rank(b)))


class HunterAgent(SafetyAgent):
    """Key ``(known_loss, -score, rng)`` with ``score = V2_WEIGHTS . features`` on a guessed board.

    Invariants: exactly one ``self.rng.random()`` call per legal move, in
    tracker order; the guessed board is built from the current observation
    and the remembered enemy-king square only.
    """

    def __init__(self, side: chess.Color, base: float, increment: float, seed: int | None,
                 strict: bool = False):
        super().__init__(side, base, increment, seed, strict, key=MATERIAL_FIRST)
        self.weights = [V2_WEIGHTS.get(name, 0.0) for name in FEATURES]
        self.enemy_king: int = chess.E8 if side == chess.WHITE else chess.E1

    def observe(self, obs: str) -> None:
        super().observe(obs)
        king = "k" if self.side == chess.WHITE else "K"
        if king in obs:
            self.enemy_king = obs.index(king)

    def guessed_board(self) -> FowBoard:
        """Visible pieces, hidden squares empty, enemy king at its best-guess square; our turn."""
        obs = self.tracker.current
        board = FowBoard(None)
        for square, char in enumerate(obs):
            if char not in "?-":
                board.set_piece_at(square, chess.Piece.from_symbol(char))
        king = chess.KING
        enemy = not self.side
        if board.king(enemy) is None:
            square = self.enemy_king
            if obs[square] != "?":
                hidden = [s for s, c in enumerate(obs) if c == "?"]
                square = min(hidden, key=lambda s: (_distance(s, self.enemy_king), s)) if hidden else square
            if board.piece_at(square) is None:
                board.set_piece_at(square, chess.Piece(king, enemy))
        board.turn = self.side
        board.castling_rights = self.tracker.rights
        return board

    def _select(self, remaining: float) -> chess.Move:
        obs = self.tracker.current
        moves = self.tracker.legal_moves()
        if not moves:
            raise NoLegalMoves()
        board = self.guessed_board()
        keyed = []
        for move in moves:
            report = king_safety(apply_move(obs, move, self.side), self.side)
            score = sum(w * x for w, x in zip(self.weights, features(board, move)) if x)
            keyed.append(((report.known_loss, -score, self.rng.random()), move, report))
        _, move, report = min(keyed, key=lambda item: item[0])
        self.last_decision = {"move": move, "report": report, "legal_moves": len(moves)}
        return move

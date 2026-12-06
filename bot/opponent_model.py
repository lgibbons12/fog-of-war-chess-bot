"""Step 4 Part D: a log-linear opponent model over hand-built move features (stdlib only).

The weight of a move is ``exp(w . f(board, move))``, where ``f`` is computed for
the side to move on a full hypothetical board (a particle). ``V2_WEIGHTS`` is
fitted offline on arena replays by ``harness.fit_opponent_model`` and pasted
here; missing features weigh 0, so ``FeatureModel({})`` is exactly uniform.

Features use python-chess queries only (no rules reimplemented), and each is
cheap, because the particle tracker evaluates every legal move of every
particle on each opponent ply.
"""
from __future__ import annotations

import math

import chess

from referee import FowBoard

VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}

FEATURES = (
    "capture",          # 1 if the move captures (including en passant)
    "capture_value",    # value of the captured piece, in pawns
    "check",            # the move attacks the enemy king
    "king_approach",    # Chebyshev distance to the enemy king, before minus after
    "near_king",        # 1 if the moved piece ends within 2 squares of the enemy king
    "advance",          # ranks moved toward the enemy side (negative = retreat)
    "promotion",        # 1 if the move promotes
    "castle",           # 1 if the move castles
    "piece_n", "piece_b", "piece_r", "piece_q", "piece_k",  # moved piece (pawn is the baseline)
    "develop",          # a knight or bishop leaves its home rank
    "escape",           # the moved piece was attacked by the enemy before moving
    "to_attacked",      # the destination is attacked by the enemy (before the move)
    "to_defended",      # the destination is defended by our own pieces (before the move)
)
PIECE_FEATURE = {chess.KNIGHT: 8, chess.BISHOP: 9, chess.ROOK: 10, chess.QUEEN: 11, chess.KING: 12}

# Weights fitted by harness.fit_opponent_model on 7,871 arena games (300,669 positions, l2 = 1,
# seed 0; the 9,992 games downloaded 2026-12-05). See docs/results/2026-12-05-opponent-fit/ (full/).
V2_WEIGHTS: dict[str, float] = {
    "capture": 1.3158,
    "capture_value": 0.5526,
    "check": 0.411,
    "king_approach": 0.0715,
    "near_king": -0.2848,
    "advance": -0.1265,
    "promotion": 1.0614,
    "castle": 2.9382,
    "piece_n": -0.691,
    "piece_b": -0.7914,
    "piece_r": -0.5192,
    "piece_q": -0.8405,
    "piece_k": -0.6982,
    "develop": 1.4035,
    "escape": 0.992,
    "to_attacked": -1.0047,
    "to_defended": 0.2188,
}


def _distance(a: int, b: int) -> int:
    """Chebyshev (king-move) distance between two squares."""
    return max(abs(chess.square_file(a) - chess.square_file(b)), abs(chess.square_rank(a) - chess.square_rank(b)))


def features(board: FowBoard, move: chess.Move) -> list[float]:
    """Feature vector of ``move`` for the side to move, in ``FEATURES`` order.

    ``move`` must be one of ``fow_moves(board)``. ``board`` is not modified
    (``gives_check`` pushes and pops internally).
    """
    us = board.turn
    them = not us
    f = [0.0] * len(FEATURES)
    piece = board.piece_type_at(move.from_square)
    if board.is_capture(move):
        f[0] = 1.0
        captured = board.piece_type_at(move.to_square)
        f[1] = float(VALUES[captured]) if captured is not None else 1.0  # None: en passant
    king = board.king(them)
    if king is not None:
        f[2] = 1.0 if board.gives_check(move) else 0.0
        after = _distance(move.to_square, king)
        f[3] = float(_distance(move.from_square, king) - after)
        f[4] = 1.0 if after <= 2 else 0.0
    step = chess.square_rank(move.to_square) - chess.square_rank(move.from_square)
    f[5] = float(step if us == chess.WHITE else -step)
    f[6] = 1.0 if move.promotion else 0.0
    f[7] = 1.0 if board.is_castling(move) else 0.0
    if piece in PIECE_FEATURE:
        f[PIECE_FEATURE[piece]] = 1.0
    home = 0 if us == chess.WHITE else 7
    if piece in (chess.KNIGHT, chess.BISHOP) and chess.square_rank(move.from_square) == home:
        f[13] = 1.0
    f[14] = 1.0 if board.is_attacked_by(them, move.from_square) else 0.0
    f[15] = 1.0 if board.is_attacked_by(them, move.to_square) else 0.0
    f[16] = 1.0 if board.is_attacked_by(us, move.to_square) else 0.0
    return f


class FeatureModel:
    """Opponent model with weight ``exp(w . f)`` per move (``OpponentModel`` protocol).

    Invariants: weights are positive and finite (the exponent is clipped to
    [-50, 50]); unknown feature names in ``weights`` raise ``KeyError``.
    """

    def __init__(self, weights: dict[str, float] | None = None):
        weights = dict(V2_WEIGHTS if weights is None else weights)
        unknown = set(weights) - set(FEATURES)
        if unknown:
            raise KeyError(f"unknown features: {sorted(unknown)}")
        self.w = [float(weights.get(name, 0.0)) for name in FEATURES]

    def weights(self, board: FowBoard, moves: list[chess.Move]) -> list[float]:
        if not any(self.w):
            return [1.0] * len(moves)
        result = []
        for move in moves:
            score = sum(w * x for w, x in zip(self.w, features(board, move)) if x)
            result.append(math.exp(max(-50.0, min(50.0, score))))
        return result

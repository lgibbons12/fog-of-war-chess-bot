"""Harness-only test opponents that see the true board (never submitted; ``bot/`` never imports this).

``oracle_attacker`` stands in for strong arena teams whose beliefs are good: on its own
turn it is handed the true board by ``harness.game.play_game`` (``see_true_board``) and

1. never makes a move that leaves its own king capturable on the true board;
2. plays a move that **forces a king capture next turn** whenever one exists: after it,
   every opponent reply leaves the opponent's king capturable (or the opponent has no
   move), the "loses next turn" pattern of v7's first arena losses
   (``docs/results/2026-12-07-v7-first-losses/``);
3. otherwise plays like ``hunter``: the highest ``V2_WEIGHTS`` feature score (the fitted
   arena move model) computed on the true board.

Ties are broken by ``rng``, one ``rng.random()`` call per candidate move. If it is not
handed a board (for example when run through the subprocess referee), it falls back
to the observation-only ``hunter`` choice, so it never crashes a game.

Why it is allowed: it runs only inside our local harness as an *opponent*. Our bot
never sees the true board, and the leakage invariant is about ``bot/``.
"""
from __future__ import annotations

import chess

from bot.agents.hunter_agent import HunterAgent
from bot.opponent_model import FEATURES, V2_WEIGHTS, features
from referee import FowBoard, fow_moves

WEIGHTS = [V2_WEIGHTS.get(name, 0.0) for name in FEATURES]


def king_capturable(board: FowBoard, victim: chess.Color) -> bool:
    """True iff ``victim``'s king is missing or attacked by the other side on ``board``."""
    king = board.king(victim)
    return king is None or board.is_attacked_by(not victim, king)


def forces_king_capture(board: FowBoard, attacker: chess.Color) -> bool:
    """Defender to move on ``board``: does every defender move leave its king capturable?

    True also when the defender has no move at all (that is a loss for them too).
    ``board`` is restored before returning.
    """
    defender = not attacker
    for reply in fow_moves(board):
        board.push(reply)
        try:
            if not king_capturable(board, defender):
                return False
        finally:
            board.pop()
    return True


def feature_score(board: FowBoard, move: chess.Move) -> float:
    return sum(w * x for w, x in zip(WEIGHTS, features(board, move)) if x)


class OracleAttacker(HunterAgent):
    """``hunter`` with the true board: perfect one-ply safety plus forced king captures.

    Invariants: the true board is used only by this harness opponent; exactly one
    ``self.rng.random()`` per legal move when it has a board (else hunter's calls).
    ``last_decision["oracle"]`` records ``"forced"``, ``"safe"`` or ``"hunter"``.
    """

    def __init__(self, side: chess.Color, base: float, increment: float, seed: int | None,
                 strict: bool = False):
        super().__init__(side, base, increment, seed, strict)
        self.true_board: FowBoard | None = None

    def see_true_board(self, board: FowBoard) -> None:
        """Called by ``harness.game.play_game`` right before our ``choose_move``."""
        self.true_board = board

    def _select(self, remaining: float) -> chess.Move:
        board, self.true_board = self.true_board, None
        if board is None or board.turn != self.side:
            move = super()._select(remaining)
            self.last_decision["oracle"] = "hunter"
            return move
        keyed = []
        for move in fow_moves(board):
            score = feature_score(board, move)
            board.push(move)
            try:
                safe = not king_capturable(board, self.side)
                forced = safe and forces_king_capture(board, self.side)
            finally:
                board.pop()
            keyed.append(((not safe, not forced, -score, self.rng.random()), move, safe, forced))
        if not keyed:
            from bot.agent import NoLegalMoves
            raise NoLegalMoves()
        _, move, safe, forced = min(keyed, key=lambda item: item[0])
        self.last_decision = {"move": move, "legal_moves": len(keyed),
                              "oracle": "forced" if forced else ("safe" if safe else "lost")}
        return move


# Harness-only agents, by name. ``harness.agents.ALL`` merges them with ``bot.agents.REGISTRY``.
HARNESS_AGENTS = {
    "oracle_attacker": OracleAttacker,
}

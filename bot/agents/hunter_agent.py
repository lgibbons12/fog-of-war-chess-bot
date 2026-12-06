"""Step 4 Part E: "hunter", a test opponent that plays like the fitted arena opponent model.

It never makes a known-losing move (same check as the safety agents). Among
the rest it picks the move with the highest ``V2_WEIGHTS`` score from
``FeaturePrior`` (``bot/move_prior.py``), computed on its own guess at the
board: visible pieces as observed, hidden squares empty, and the enemy king on
its last-seen square.

It's a harness opponent for gates, not a submission candidate. It sees only
observations, like every agent.
"""
from __future__ import annotations

import chess

from bot.agent import NoLegalMoves
from bot.agents.safety_agent import MATERIAL_FIRST, SafetyAgent
from bot.move_prior import FeaturePrior
from bot.safety import apply_move, king_safety


class HunterAgent(SafetyAgent):
    """Key ``(known_loss, -score, rng)`` with ``score`` from ``FeaturePrior``.

    Invariants: exactly one ``self.rng.random()`` call per legal move, in
    tracker order; the prior sees every observation the agent sees.
    """

    def __init__(self, side: chess.Color, base: float, increment: float, seed: int | None,
                 strict: bool = False):
        super().__init__(side, base, increment, seed, strict, key=MATERIAL_FIRST)
        self.prior = FeaturePrior(side)

    def observe(self, obs: str) -> None:
        super().observe(obs)
        self.prior.observe(obs)

    def _select(self, remaining: float) -> chess.Move:
        obs = self.tracker.current
        moves = self.tracker.legal_moves()
        if not moves:
            raise NoLegalMoves()
        scores = self.prior.scores(self.tracker.rights, moves)
        keyed = []
        for move, score in zip(moves, scores):
            report = king_safety(apply_move(obs, move, self.side), self.side)
            keyed.append(((report.known_loss, -score, self.rng.random()), move, report))
        _, move, report = min(keyed, key=lambda item: item[0])
        self.last_decision = {"move": move, "report": report, "legal_moves": len(moves)}
        return move

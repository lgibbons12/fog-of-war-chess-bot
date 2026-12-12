"""Experimental v16 safety pass after a fully hidden opponent move."""
from __future__ import annotations

from collections import Counter
import time

import chess

from bot.agents.misty_sf_agent import MistySfAgent


def hidden_sliders(board: chess.Board, move: chess.Move, view: str,
                   side: chess.Color) -> list[int]:
    """Find hidden rooks and queens that can take our king after move."""
    if not board.is_pseudo_legal(move):
        return []
    board.push(move)
    try:
        king = board.king(side)
        if king is None:
            return []
        sliders = board.rooks | board.queens
        return [sq for sq in board.attackers(not side, king)
                if sliders & chess.BB_SQUARES[sq] and view[sq] == "?"]
    finally:
        board.pop()


class HiddenSafetyAgent(MistySfAgent):
    """Give near-tied moves a second safety check on unchanged-view turns."""

    score_margin = 0.10
    max_alternatives: int | None = 7

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.unchanged_reply = False

    def observe(self, obs: str) -> None:
        previous = self._prev_view
        super().observe(obs)
        after_opponent = self.ply > 0 and (self.ply % 2 == 0) == self.side
        self.unchanged_reply = after_opponent and previous == obs

    def _select(self, remaining: float) -> chess.Move:
        self._hidden_clock = remaining
        return super()._select(remaining)

    def _scored_move(self, moves: list[chess.Move], deadline: float,
                     size: int) -> chess.Move | None:
        baseline = super()._scored_move(moves, deadline, size)
        if (baseline is None or "evals" not in self.stats or size < 2
                or not self.unchanged_reply or self._hidden_clock < 90.0):
            return baseline
        started = time.perf_counter()
        wall = getattr(self, "_hard_move_deadline", started + 3.0)
        choice = self._hidden_safety(baseline, min(started + 3.0, wall))
        self.stats["hidden_seconds"] = time.perf_counter() - started
        return choice

    def _hidden_safety(self, baseline: chess.Move, deadline: float) -> chess.Move:
        """Compare plausible attacks separately from their uniform frequency."""
        keys = self.last_keys
        candidates = sorted(
            (m for m in keys if m != baseline and keys[m] >= keys[baseline] - self.score_margin),
            key=lambda m: (keys[m], self.last_rawmean.get(m, 0)),
            reverse=True,
        )[:self.max_alternatives]
        if not candidates:
            return baseline
        view = self.tracker.current
        witnesses = {}
        support = Counter()
        sample = []
        for board in self._boards(8192):
            if time.perf_counter() > deadline - 0.75:
                break
            sample.append(board)
            for sq in hidden_sliders(board, baseline, view, self.side):
                signature = (sq, board.piece_type_at(sq))
                support[signature] += 1
                witnesses.setdefault(signature, board)
        distinct = [board for sig, board in witnesses.items() if support[sig] >= 2]
        self.stats["hidden_boards"] = len(sample)
        self.stats["hidden_threats"] = len(distinct)
        self.stats["hidden_baseline"] = baseline.uci()
        if not distinct:
            return baseline
        candidates = [baseline] + [m for m in candidates if not self._visible_hang(sample[0], m)]
        if len(candidates) == 1:
            return baseline
        uniform = self._risk_many(sample, candidates)
        targeted = self._risk_many(distinct, candidates)
        eligible = [m for m in candidates if uniform[m][0] <= uniform[baseline][0]]
        best = min(eligible, key=lambda m: (
            targeted[m][0], uniform[m][0], -keys[m], -self.last_rawmean.get(m, 0),
        ))
        self.stats["hidden_risk"] = (uniform[baseline][0], uniform[best][0])
        self.stats["hidden_witness_risk"] = (targeted[baseline][0], targeted[best][0])
        return best

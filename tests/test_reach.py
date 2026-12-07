"""ReachPossibilityTracker: same supports as the base tracker; budgets never exclude the truth."""
from __future__ import annotations

import random
from collections import Counter
import unittest

import chess

from bot.possibility import PossibilityTracker
from bot.reach import ReachPossibilityTracker
from referee import FowBoard, fow_moves, observation, outcome


def _random_game(seed: int, plies: int):
    rng = random.Random(seed)
    board = FowBoard()
    frames = []
    for _ in range(plies):
        moves = sorted(fow_moves(board), key=lambda m: m.uci())
        if not moves or outcome(board, Counter()) is not None:
            break
        move = rng.choice(moves)
        frames.append((board.copy(), move))
        board.push(move)
    return frames


class ReachTests(unittest.TestCase):
    def test_supports_match_and_truth_fits_budget(self):
        for seed in range(6):
            for side in (chess.WHITE, chess.BLACK):
                base = PossibilityTracker(side, strict=True)
                reach = ReachPossibilityTracker(side, strict=True)
                prev, last = None, None
                for ply, (board, move) in enumerate(_random_game(seed, 60)):
                    obs = observation(board, side)
                    base.on_observation(obs, ply, last, prev)
                    reach.on_observation(obs, ply, last, prev)
                    prev = obs
                    if (ply % 2 == 0) == side:
                        last = move
                    self.assertEqual([(h.types, h.squares) for h in base.hyps],
                                     [(h.types, h.squares) for h in reach.hyps])
                    tight = reach.tight_squares()
                    for sq, piece in board.piece_map().items():
                        if piece.color == side:
                            continue
                        kind = piece.symbol().upper()
                        self.assertTrue(any(t & chess.BB_SQUARES[sq] and kind in h.types
                                            for t, h in zip(tight, reach.hyps)),
                                        f"seed {seed} ply {ply}: {kind} on {chess.square_name(sq)} excluded")
                    for turns, dists in reach.budget_view():
                        self.assertLessEqual(sum(min(d.values()) for d in dists), turns)


if __name__ == "__main__":
    unittest.main()

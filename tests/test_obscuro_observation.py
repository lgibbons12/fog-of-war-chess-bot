"""The obscuro agent's string-to-Observation translation matches Misty's own.

Misty builds its Observation from the true transition; the agent rebuilds it
from the 64-character arena string. On random referee games the two must
agree on every field the belief filter reads (visibility, visible pieces, own
capture square), and the agent's landing square must never contradict the
truth. Skips when the vendored Rust core or Misty cannot load (e.g. Windows).
"""
from __future__ import annotations

import random
import sys
import unittest
from pathlib import Path

import chess

from referee import FowBoard, fow_moves, observation

VENDOR = Path(__file__).resolve().parents[1] / "bot" / "vendor"


def _load():
    sys.path.insert(0, str(VENDOR))
    try:
        from fow_chess import rust_health
        from fow_chess.observation import observation_from_transition
        if not rust_health.available():
            return None
        return observation_from_transition
    except Exception:
        return None


class ObservationTranslationTest(unittest.TestCase):
    def test_random_games_match_misty(self):
        truth_obs = _load()
        if truth_obs is None:
            self.skipTest("Misty / fow_rust unavailable on this platform")
        from bot.agents.obscuro_agent import ObscuroAgent
        checked = 0
        for game in range(40):
            rng = random.Random(game)
            board = FowBoard()
            # Agents only for their translation helper; no search is run.
            agents = {side: ObscuroAgent.__new__(ObscuroAgent) for side in (chess.WHITE, chess.BLACK)}
            for side, agent in agents.items():
                agent.side = side
                agent.last_move = None
                agent._prev_view = observation(board, side)
                from fow_chess.observation import Observation
                agent._Observation = Observation
            for _ in range(160):
                moves = fow_moves(board)
                if not moves:
                    break
                move = rng.choice(moves)
                prev = board.copy()
                mover = board.turn
                board.push(move)
                agents[mover].last_move = move
                for side, agent in agents.items():
                    view = observation(board, side)
                    mine = agent._observation(view, after_own_move=(side == mover))
                    real = truth_obs(prev, board.copy(stack=False), side)
                    self.assertEqual(set(mine.visibility_mask), set(real.visibility_mask))
                    self.assertEqual(mine.visible_pieces, real.visible_pieces)
                    self.assertEqual(mine.own_capture_square, real.own_capture_square, (prev.fen(), move.uci(), side, agent._prev_view, view))
                    if mine.opp_capture_landing_square is not None:
                        self.assertEqual(mine.opp_capture_landing_square, real.opp_capture_landing_square)
                    agent._prev_view = view
                    checked += 1
                if board.king(chess.WHITE) is None or board.king(chess.BLACK) is None:
                    break
        self.assertGreater(checked, 1000)


if __name__ == "__main__":
    unittest.main()

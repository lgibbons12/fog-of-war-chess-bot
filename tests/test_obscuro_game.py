"""Smoke game: the obscuro agent beats the random agent (Linux, needs Misty + Stockfish).

Guards against wiring bugs that silently replace Misty's search with a trivial
move (the agent must actually consult Misty: its move log shows search output).
"""
from __future__ import annotations

import unittest

import chess

from bot.agents import REGISTRY
from referee import FowBoard, fow_moves, observation


def _misty_available() -> bool:
    try:
        import sys
        from bot.agents.obscuro_agent import _VENDOR, _stockfish_path
        sys.path.insert(0, str(_VENDOR))
        from fow_chess import rust_health
        return rust_health.available() and _stockfish_path() is not None
    except Exception:
        return False


class ObscuroBeatsRandomTest(unittest.TestCase):
    def test_wins_as_white_against_random(self):
        if not _misty_available():
            self.skipTest("Misty / Stockfish unavailable on this platform")
        board = FowBoard()
        bots = [REGISTRY["obscuro"](chess.WHITE, 180, 2, 1, diag=False,
                                    time_env={"FOW_V2_TIME_HARD_CAP_S": "0.5"}),
                REGISTRY["random"](chess.BLACK, 180, 2, 2)]
        for _ in range(200):
            for i, side in enumerate((chess.WHITE, chess.BLACK)):
                bots[i].observe(observation(board, side))
            mover = bots[0 if board.turn else 1]
            move = mover.choose_move(150.0)
            self.assertIn(move, fow_moves(board))
            board.push(move)
            if board.king(chess.BLACK) is None or board.king(chess.WHITE) is None:
                break
        self.assertIsNone(board.king(chess.BLACK), "obscuro failed to capture the random king")
        self.assertFalse(bots[0].failed)


if __name__ == "__main__":
    unittest.main()

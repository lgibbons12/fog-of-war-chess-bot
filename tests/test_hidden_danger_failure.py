"""A failure inside the hidden-danger penalty must switch only that penalty off.

Regression test: ``_component_failed("hidden_danger")`` used to set the weight to None, so
``self.hidden_danger <= 0.0`` raised a TypeError on every later move, and the protocol's
fallback guard then played a uniformly random move for the rest of the game.
"""
from __future__ import annotations

import io
import unittest
from contextlib import redirect_stderr
from unittest import mock

import chess

from bot.agents import REGISTRY
from bot.agents import hybrid_misty_agent as hybrid
from referee import FowBoard, fow_moves, observation


def _boom(*args, **kwargs):
    raise RuntimeError("injected hidden-danger failure")


class HiddenDangerFailureTests(unittest.TestCase):
    def test_failure_switches_penalty_off_and_later_moves_still_search(self):
        board = FowBoard()
        agent = REGISTRY["hybrid_all_hd"](chess.WHITE, 180.0, 2.0, 0)
        calls = mock.Mock(side_effect=_boom)
        with mock.patch.object(hybrid, "hidden_danger_of", calls), redirect_stderr(io.StringIO()):
            replies = ["e7e5", "b8c6", "g8f6", "f8c5"]
            for reply in replies:
                agent.observe(observation(board, chess.WHITE))
                move = agent.choose_move(180.0)   # must never raise, before or after the failure
                self.assertIn(move, fow_moves(board))
                board.push(move)
                agent.observe(observation(board, chess.WHITE))
                reply_move = chess.Move.from_uci(reply)
                if reply_move not in fow_moves(board):
                    break
                board.push(reply_move)
        agent.close()
        self.assertGreaterEqual(calls.call_count, 1, "the penalty was never reached")
        self.assertEqual(calls.call_count, 1, "the penalty ran again after being switched off")
        self.assertIn("hidden_danger", agent.off)
        self.assertEqual(agent.hidden_danger, 0.0)
        self.assertEqual(agent.king_look, 0.0)


if __name__ == "__main__":
    unittest.main()

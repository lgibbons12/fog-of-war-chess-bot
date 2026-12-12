"""Regression checks for the hidden-rook and hidden-queen safety pass."""
from unittest import TestCase
from unittest.mock import patch

import chess

from bot.agents.hidden_safety_agent import HiddenSafetyAgent, hidden_sliders
from bot.agents.misty_sf_agent import FowRulesBoard, MistySfAgent


class HiddenSafetyTests(TestCase):
    def test_hidden_queen_and_block(self):
        board = FowRulesBoard("k7/8/8/1P6/8/4q3/8/2B3K1 w - - 0 1")
        before = board.fen()
        view = ["?"] * 64
        push = chess.Move.from_uci("b5b6")
        block = chess.Move.from_uci("c1e3")
        self.assertEqual(hidden_sliders(board, push, view, chess.WHITE), [chess.E3])
        self.assertEqual(hidden_sliders(board, block, view, chess.WHITE), [])
        view[chess.E3] = "q"
        self.assertEqual(hidden_sliders(board, push, view, chess.WHITE), [])
        self.assertEqual(board.fen(), before)

    def test_identical_view_triggers_only_after_opponent_ply(self):
        def advance(agent, obs):
            agent.ply += 1
            agent._prev_view = obs

        for side in (chess.WHITE, chess.BLACK):
            agent = HiddenSafetyAgent.__new__(HiddenSafetyAgent)
            agent.side = side
            agent.ply = -1
            agent._prev_view = None
            with patch.object(MistySfAgent, "observe", advance):
                agent.observe("?" * 64)
                self.assertFalse(agent.unchanged_reply)
                agent.observe("?" * 64)
                self.assertEqual(agent.unchanged_reply, not side)
                agent.observe("?" * 64)
                self.assertEqual(agent.unchanged_reply, side)
                agent.observe("-" * 64)
                self.assertFalse(agent.unchanged_reply)

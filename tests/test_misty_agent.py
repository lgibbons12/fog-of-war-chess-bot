"""Exercise the new agent's clock and observation protocol boundaries."""
from __future__ import annotations

import unittest

import chess

from bot.agents.misty_agent import MistyAgent, move_budget
from bot.misty_clock import MistyClock, game_phase
from referee import FowBoard, fow_moves, observation


class MistyAgentTests(unittest.TestCase):
    def test_phase_clock_saves_opening_credit_for_tactical_turns(self):
        clock = MistyClock(180.0, 2.0, 0.20)
        opening = clock.allocate(180.0, "opening", 0, tactical=False, uncertain=False,
                                forced=False, depleted=False)
        middle = clock.allocate(179.8, "middlegame", 20, tactical=False, uncertain=False,
                                forced=False, depleted=False)
        tactical = clock.allocate(179.6, "middlegame", 24, tactical=True, uncertain=True,
                                  forced=False, depleted=False)
        self.assertLess(opening.seconds, middle.seconds)
        self.assertGreaterEqual(tactical.seconds, middle.seconds)
        self.assertLessEqual(clock.credit, 0.30)

    def test_phase_is_observation_only(self):
        view = "RNBQKBNRPPPPPPPP----------------????????????????????????????????"
        self.assertEqual(game_phase(view, chess.WHITE, 0), "opening")
        self.assertEqual(game_phase(view, chess.WHITE, 20), "middlegame")
    def test_budget_spends_more_after_opening_and_protects_low_clock(self):
        def budget(remaining, ply):
            return move_budget(remaining, 2.0, ply, threatened=False, cap=2.4)

        self.assertLess(budget(180.0, 0), budget(180.0, 10))
        self.assertLess(budget(0.05, 40), 0.05)
        self.assertLess(budget(3.0, 40), 2.0)

    def test_black_consumes_initial_and_post_opponent_views(self):
        board = FowBoard()
        agent = MistyAgent(chess.BLACK, 180, 2, 0, strict=True, use_profile=False,
                           fixed_seconds=0.20, max_expansions=0)
        agent.observe(observation(board, chess.BLACK))
        board.push(chess.Move.from_uci("e2e4"))
        agent.observe(observation(board, chess.BLACK))
        self.assertIn(agent.choose_move(180), fow_moves(board))
        self.assertFalse(agent.pending_views)
        self.assertGreater(agent.last_decision["belief_worlds"], 0)
        self.assertGreater(agent.last_decision["search_worlds"], 0)

    def test_low_clock_fallback_remains_legal_after_own_move(self):
        board = FowBoard()
        agent = MistyAgent(chess.WHITE, 180, 2, 0, strict=True, use_profile=False)
        agent.observe(observation(board, chess.WHITE))
        board.push(agent.choose_move(0.0))
        agent.observe(observation(board, chess.WHITE))
        board.push(chess.Move.from_uci("e7e5"))
        agent.observe(observation(board, chess.WHITE))
        self.assertIn(agent.choose_move(0.0), fow_moves(board))
        self.assertTrue(agent.last_decision["belief_depleted"])
        self.assertEqual(agent.last_decision["search_expansions"], 0)

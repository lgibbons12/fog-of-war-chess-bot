"""Exercise the new agent's clock and observation protocol boundaries."""
from __future__ import annotations

import unittest
import time
from types import SimpleNamespace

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

    def test_risk_aware_roots_avoid_known_unrecapturable_material_loss(self):
        board = FowBoard("8/8/1R4p1/P4pk1/8/r1p5/2K2P2/8 w - - 3 37")
        agent = MistyAgent(chess.WHITE, 180, 2, 0, use_profile=False)
        rook_hang, king_move = map(chess.Move.from_uci, ("b6b2", "c2d1"))

        roots, king_risk, pruned = agent._risk_aware_roots(
            [rook_hang, king_move], [board], [board], [1.0], observation(board, chess.WHITE),
            time.perf_counter() + 1)

        self.assertIn(king_move, roots)
        self.assertNotIn(rook_hang, roots)
        self.assertEqual(king_risk, 0)
        self.assertEqual(pruned, 1)

    def test_risk_aware_roots_use_posterior_king_capture_probability(self):
        rook_on_e_file = FowBoard("4r2k/8/8/8/8/8/8/4K3 w - - 0 1")
        rook_on_f_file = FowBoard("5r1k/8/8/8/8/8/8/4K3 w - - 0 1")
        first, second = map(chess.Move.from_uci, ("e1e2", "e1f2"))
        agent = MistyAgent(chess.WHITE, 180, 2, 0, use_profile=False)
        agent.belief = SimpleNamespace(weights=(0.2, 0.8))

        roots, king_risk, _ = agent._risk_aware_roots(
            [first, second], [rook_on_e_file, rook_on_f_file], [rook_on_e_file, rook_on_f_file],
            [0.2, 0.8], observation(rook_on_e_file, chess.WHITE), time.perf_counter() + 1)

        self.assertEqual(roots, [first])
        self.assertAlmostEqual(king_risk, 0.2)

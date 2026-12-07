"""Misty's belief respects the course's observations, repetition, and clock."""
from __future__ import annotations

import random
import unittest

import chess

from bot.misty_belief import MistyBelief
from referee import FowBoard, observation, position_key


class MistyBeliefTests(unittest.TestCase):
    def test_en_passant_and_castling_match_the_referee(self):
        for coverage in (False, True):
            with self.subTest(coverage=coverage):
                self.check_en_passant_and_castling(coverage)

    def check_en_passant_and_castling(self, coverage: bool):
        board = FowBoard("4k3/3p4/8/4P3/8/8/8/4K2R b K - 0 1")
        belief = MistyBelief(chess.WHITE, random.Random(0), start=board, coverage=coverage)
        deadline = float("inf")
        self.assertTrue(belief.update(observation(board, chess.WHITE), None, deadline=deadline))
        board.push_uci("d7d5")
        current_view = observation(board, chess.WHITE)
        self.assertTrue(belief.update(current_view, None, deadline=deadline))
        self.assertTrue(all(world.ep_square == chess.D6 for world in belief.boards))

        castle = board.push_uci("e1g1")
        current_view = observation(board, chess.WHITE)
        self.assertTrue(belief.update(current_view, castle, deadline=deadline))
        self.assertIn(position_key(board), {position_key(world) for world in belief.boards})
        self.assertTrue(all(observation(world, chess.WHITE) == current_view for world in belief.boards))

    def test_draw_history_survives_until_the_third_repetition(self):
        board = FowBoard("4k3/8/8/8/8/8/8/4K3 w - - 0 1")
        belief = MistyBelief(chess.WHITE, random.Random(0), start=board, max_boards=2048)
        deadline = float("inf")
        belief.update(observation(board, chess.WHITE), None, deadline=deadline)
        line = ("e1d1", "e8d8", "d1e1", "d8e8") * 2
        for ply, uci in enumerate(line, start=1):
            actor = board.turn
            move = board.push_uci(uci)
            belief.update(observation(board, chess.WHITE), move if actor else None, deadline=deadline)
            history_retained = any(world.move_stack == board.move_stack for world in belief.boards)
            self.assertEqual(history_retained, ply < len(line), uci)
        self.assertFalse(belief.truncated)

    def test_cap_and_deadline_never_return_outdated_boards(self):
        board = FowBoard()
        belief = MistyBelief(chess.BLACK, random.Random(0), max_boards=1)
        belief.update(observation(board, chess.BLACK), None, deadline=float("inf"))
        board.push_uci("g1f3")
        self.assertTrue(belief.update(observation(board, chess.BLACK), None, deadline=float("inf")))
        self.assertTrue(belief.last_cap_hit)
        self.assertTrue(belief.truncated)
        self.assertEqual(len(belief.boards), 1)

        move = board.push_uci("g8f6")
        self.assertFalse(belief.update(observation(board, chess.BLACK), move, deadline=0.0))
        self.assertTrue(belief.last_deadline_hit)
        self.assertTrue(belief.depleted)
        self.assertEqual(belief.boards, ())

    def test_coverage_reserve_recovers_a_referee_consistent_world(self):
        board = FowBoard()
        belief = MistyBelief(chess.BLACK, random.Random(0), max_boards=1, coverage=True)
        deadline = float("inf")
        belief.update(observation(board, chess.BLACK), None, deadline=deadline)
        board.push_uci("g1h3")
        self.assertTrue(belief.update(observation(board, chess.BLACK), None, deadline=deadline))
        self.assertNotIn(position_key(board), {position_key(world) for world in belief.boards})

        move = board.push_uci("d7d6")
        view = observation(board, chess.BLACK)
        self.assertTrue(belief.update(view, move, deadline=deadline))
        self.assertEqual(belief.reserve_recoveries, 1)
        self.assertEqual(tuple(position_key(world) for world in belief.boards), (position_key(board),))
        self.assertEqual(observation(belief.boards[0], chess.BLACK), view)

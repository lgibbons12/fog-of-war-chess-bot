from __future__ import annotations

import random
import time
import unittest
from unittest.mock import patch

import chess

from bot.misty_search import _Deadline, _Search, search
from referee import FowBoard, fow_moves, observation


class MistySearchTest(unittest.TestCase):
    def test_world_weights_are_accepted_by_search(self):
        board = FowBoard()
        roots = fow_moves(board)
        result = search([board], roots, board.turn, random.Random(0),
                        deadline=time.perf_counter() + 5, max_expansions=0,
                        world_weights=[1.0])
        self.assertIn(result.move, roots)
        self.assertEqual(result.worlds, 1)

    def test_expired_deadline_returns_ranked_legal_fallback(self):
        board = FowBoard()
        roots = list(reversed(fow_moves(board)))
        decision = search([board], roots, board.turn, random.Random(1),
                          deadline=0.0, max_expansions=16)
        self.assertEqual(decision.move, roots[0])
        self.assertEqual(decision.max_depth, 0)
        self.assertTrue(decision.timed_out)

    def test_completed_pass_is_retained_when_expansion_times_out(self):
        board = FowBoard()
        roots = fow_moves(board)
        shallow = search([board], roots, board.turn, random.Random(0),
                         deadline=time.perf_counter() + 5, max_expansions=0)
        with patch.object(_Search, "grow", side_effect=_Deadline):
            cut_off = search([board], roots, board.turn, random.Random(0),
                             deadline=time.perf_counter() + 5, max_expansions=16)
        self.assertEqual(cut_off.move, shallow.move)
        self.assertEqual(cut_off.iterations, 1)
        self.assertEqual(cut_off.expansions, 0)
        self.assertTrue(cut_off.timed_out)

    def test_search_grows_across_worlds_and_profiles_only_opponent(self):
        a, b = FowBoard(), FowBoard()
        for board, reply in ((a, "a7a6"), (b, "b7b6")):
            board.push_uci("g1f3")
            board.push_uci(reply)
        self.assertEqual(observation(a, chess.WHITE), observation(b, chess.WHITE))
        roots = fow_moves(a)
        calls = []

        def profile(board, moves):
            calls.append(board.turn)
            return {moves[0]: 1.0}

        result = search([a, b], roots, chess.WHITE, random.Random(0),
                        deadline=time.perf_counter() + 5, max_expansions=8,
                        opponent_profile=profile)
        self.assertIn(result.move, roots)
        self.assertEqual(result.worlds, 2)
        self.assertEqual(result.expansions, 8)
        self.assertGreater(result.max_depth, 1)
        self.assertGreater(result.profile_infosets, 0)
        self.assertEqual(set(calls), {chess.BLACK})
        self.assertEqual([move.uci() for move in a.move_stack], ["g1f3", "a7a6"])
        self.assertEqual([move.uci() for move in b.move_stack], ["g1f3", "b7b6"])

    def test_referee_king_capture_ends_tree_before_the_next_move(self):
        board = FowBoard("4r3/7k/8/8/8/8/8/R3K3 w - - 0 1")
        losing, safe = map(chess.Move.from_uci, ("a1a8", "e1d1"))
        result = search([board], [losing, safe], chess.WHITE, random.Random(0),
                        deadline=time.perf_counter() + 5, max_expansions=0)
        self.assertEqual(result.move, safe)

    def test_reply_search_avoids_a_material_trap(self):
        board = FowBoard("3r3k/8/3p4/8/8/8/4P3/K2Q4 w - - 0 1")
        capture, quiet = map(chess.Move.from_uci, ("d1d6", "e2e3"))
        choices = [capture, quiet]
        shallow = search([board], choices, chess.WHITE, random.Random(0),
                         deadline=time.perf_counter() + 5, max_expansions=0)
        deep = search([board], choices, chess.WHITE, random.Random(0),
                      deadline=time.perf_counter() + 5, max_expansions=1)
        self.assertEqual(shallow.move, capture)
        self.assertEqual(deep.move, quiet)
        self.assertEqual(deep.max_depth, 2)

    def test_tactical_growth_compares_several_deep_root_alternatives(self):
        boards = []
        for reply in ("a7a6", "b7b6", "c7c6", "h7h6"):
            board = FowBoard()
            board.push_uci("g1f3")
            board.push_uci(reply)
            boards.append(board)
        roots = fow_moves(boards[0])
        original, tactical = [search(boards, roots, chess.WHITE, random.Random(0),
                                     deadline=time.perf_counter() + 5, max_expansions=64,
                                     depth_priority=mode) for mode in (False, True)]
        self.assertEqual(tactical.worlds, original.worlds)
        self.assertEqual(tactical.expansions, original.expansions)
        self.assertGreater(tactical.max_depth, original.max_depth)
        self.assertGreater(tactical.root_continuations, original.root_continuations)
        self.assertGreater(tactical.root_counter_replies, original.root_counter_replies)

    def test_root_preserves_threefold_repetition(self):
        board = FowBoard("6nk/8/8/8/8/8/8/KQ4N1 w - - 0 1")
        for move in ("g1f3", "g8f6", "f3g1", "f6g8", "g1f3", "g8f6", "f3g1"):
            board.push_uci(move)
        alternative, draw = map(chess.Move.from_uci, ("f6d5", "f6g8"))
        for mode in (False, True):
            with self.subTest(depth_priority=mode):
                result = search([board], [alternative, draw], chess.BLACK, random.Random(0),
                                deadline=time.perf_counter() + 5, max_expansions=0,
                                depth_priority=mode)
                self.assertEqual(result.move, draw)


if __name__ == "__main__":
    unittest.main()

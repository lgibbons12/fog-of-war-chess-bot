"""Tests for the experimental deep search (bot/deep_search.py, bot/deep_worker.py)."""
from __future__ import annotations

import os
import time
import unittest

import chess

from bot import deep_search as ds
from bot.agents.hybrid_misty_agent import deep_budget
from referee import FowBoard, fow_moves


def _search(fen: str, depth: int = 3, helper=None, prune: bool = True):
    board = FowBoard(fen)
    roots = fow_moves(board)
    return board, ds.search([board], roots, board.turn, deadline=time.perf_counter() + 60,
                            helper=helper, max_depth=depth, prune=prune)


class DeepSearchTest(unittest.TestCase):
    def test_takes_the_king(self):
        board, result = _search("4k3/8/8/8/8/8/4R3/4K3 w - - 0 1", depth=2)
        self.assertEqual(result.move, chess.Move.from_uci("e2e8"))

    def test_does_not_take_a_guarded_knight_with_the_queen(self):
        # Qxd5 wins a knight but loses the queen to exd5; any other move keeps the queen.
        board, result = _search("4k3/8/4p3/3n4/8/8/8/3QK3 w - - 0 1", depth=2)
        self.assertNotEqual(result.move, chess.Move.from_uci("d1d5"))
        self.assertIn(chess.Move.from_uci("d1d5"), result.pruned_moves)

    def test_takes_a_free_knight(self):
        board, result = _search("4k3/pppppppp/8/8/6n1/8/8/3QK3 w - - 0 1", depth=2)
        self.assertEqual(result.move, chess.Move.from_uci("d1g4"))

    def test_moves_the_king_out_of_a_capture(self):
        # Black rook attacks our king on e1 along the e-file; the king must step aside.
        board, result = _search("4k3/8/8/8/8/8/8/r3K3 w - - 0 1", depth=2)
        after = board.copy(stack=False)
        after.push(result.move)
        self.assertFalse(after.is_attacked_by(chess.BLACK, after.king(chess.WHITE)))

    def test_see_values(self):
        board = FowBoard("4k3/8/4p3/3n4/8/8/8/3QK3 w - - 0 1")
        self.assertEqual(ds.see_move(board, chess.Move.from_uci("d1d5")), 320 - 900)
        board = FowBoard("4k3/8/8/3n4/8/8/8/3QK3 w - - 0 1")
        self.assertEqual(ds.see_move(board, chess.Move.from_uci("d1d5")), 320)

    def test_deadline_respected_and_boards_unchanged(self):
        board = FowBoard()
        for uci in ("e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "g8f6"):
            board.push_uci(uci)
        fen = board.fen()
        stack = len(board.move_stack)
        roots = fow_moves(board)
        started = time.perf_counter()
        result = ds.search([board], roots, board.turn, deadline=started + 0.3)
        self.assertLess(time.perf_counter() - started, 0.45)
        self.assertEqual(board.fen(), fen)
        self.assertEqual(len(board.move_stack), stack)
        self.assertIn(result.move, roots)

    def test_tt_key_includes_history_ply_and_halfmove(self):
        board = FowBoard()
        searcher = ds.BoardSearcher(time.perf_counter() + 60)
        initial = (*searcher._history_key(board), 3)

        board.push_uci("g1f3")
        board.push_uci("g8f6")
        board.push_uci("f3g1")
        board.push_uci("f6g8")
        repeated = (*searcher._history_key(board), 3)

        self.assertNotEqual(initial, repeated)

    def test_repetition_and_50_move_draw_detection(self):
        board = FowBoard()
        searcher = ds.BoardSearcher(time.perf_counter() + 60)
        for uci in ("g1f3", "g8f6", "f3g1", "f6g8",
                    "g1f3", "g8f6", "f3g1", "f6g8"):
            board.push_uci(uci)
        self.assertTrue(searcher._drawn(board))

        clock = FowBoard()
        clock.halfmove_clock = 100
        self.assertTrue(searcher._drawn(clock))

    def test_past_deadline_falls_back_to_first_root(self):
        board = FowBoard()
        roots = fow_moves(board)
        result = ds.search([board], roots, board.turn, deadline=time.perf_counter() - 1)
        self.assertEqual(result.move, roots[0])
        self.assertEqual(result.depth, 0)

    @unittest.skipUnless(os.name == "posix", "helper needs POSIX pipes")
    def test_two_processes_choose_the_same_move(self):
        from bot.deep_worker import SearchHelper
        helper = SearchHelper()
        self.assertTrue(helper.alive)
        try:
            boards = []
            for line in ("e2e4 e7e5 g1f3 b8c6", "e2e4 e7e5 g1f3 d7d6", "e2e4 e7e5 g1f3 g8f6"):
                board = FowBoard()
                for uci in line.split():
                    board.push_uci(uci)
                boards.append(board)
            roots = sorted(set(fow_moves(boards[0])) & set(fow_moves(boards[1])) & set(fow_moves(boards[2])),
                           key=lambda m: m.uci())
            one = ds.search(boards, roots, chess.WHITE, deadline=time.perf_counter() + 60, max_depth=3)
            two = ds.search(boards, roots, chess.WHITE, deadline=time.perf_counter() + 60, max_depth=3,
                            helper=helper)
            self.assertTrue(two.parallel)
            self.assertEqual(one.move, two.move)
            self.assertEqual(one.root_scores, two.root_scores)
        finally:
            helper.close()

    def test_budget_is_time_safe(self):
        # Simulate a 500-move game at the full budget: the clock never drops below 10 s.
        remaining, low = 180.0, 180.0
        for move in range(500):
            spent = deep_budget(remaining, 2.0, 2 * move, "middlegame" if move > 6 else "opening",
                                tactical=move % 3 == 0)
            remaining = remaining - spent + 2.0
            low = min(low, remaining)
        self.assertGreater(low, 10.0)
        self.assertLess(deep_budget(180.0, 2.0, 30, "middlegame", tactical=True), 5.01)


if __name__ == "__main__":
    unittest.main()

"""Stockfish leaf values for the GT-CFR search (bot/stockfish_leaf.py, Dec 7 experiment)."""
from __future__ import annotations

import random
import time
import unittest

import chess

from bot import stockfish_leaf
from bot.misty_search import search
from bot.stockfish_engine import find_binary
from referee import FowBoard, fow_moves


class PureFunctionTest(unittest.TestCase):
    def test_squash_matches_material_scale_and_bound(self):
        self.assertAlmostEqual(stockfish_leaf.squash(100), 0.19738, places=4)
        self.assertEqual(stockfish_leaf.squash(10_000), 0.99)
        self.assertEqual(stockfish_leaf.squash(-10_000), -0.99)

    def test_engine_safe(self):
        self.assertTrue(stockfish_leaf.engine_safe(FowBoard()))
        self.assertFalse(stockfish_leaf.engine_safe(FowBoard("4k3/8/8/8/8/8/8/P3K3 w - - 0 1")))  # pawn on rank 1
        self.assertFalse(stockfish_leaf.engine_safe(FowBoard("8/8/8/8/8/8/8/4K3 w - - 0 1")))  # no black king
        # Side not to move in check (a referee terminal; never sent to the engine).
        self.assertFalse(stockfish_leaf.engine_safe(FowBoard("4k3/4R3/8/8/8/8/8/4K3 w - - 0 1")))
        # Piece counts no promotion can reach make Stockfish 19 exit ("Too many pieces").
        self.assertFalse(stockfish_leaf.engine_safe(FowBoard("4k3/8/8/8/8/QQQ5/PPPPPPPP/4K3 w - - 0 1")))
        self.assertTrue(stockfish_leaf.engine_safe(FowBoard("4k3/8/8/8/8/QQ6/1PPPPPPP/4K3 w - - 0 1")))


@unittest.skipIf(find_binary() is None, "no Stockfish binary (scripts/fetch_stockfish.sh)")
class EngineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.leaf = stockfish_leaf.StockfishLeaf(find_binary(), "depth 1", engines=2)

    @classmethod
    def tearDownClass(cls):
        cls.leaf.close()

    def test_signs_and_side(self):
        up_queen = FowBoard("4k3/8/8/8/8/8/8/3QK3 w - - 0 1")
        white, = self.leaf.values([up_queen], chess.WHITE)
        black, = self.leaf.values([up_queen], chess.BLACK)
        self.assertGreater(white, 0.6)  # SF 19 normalizes cp; a queen is ~500
        self.assertAlmostEqual(white, -black)

    def test_no_legal_chess_move_is_a_loss(self):
        stalemate = FowBoard("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
        mate = FowBoard("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1")
        self.assertEqual(self.leaf.values([stalemate, mate], chess.BLACK), [-0.99, -0.99])
        self.assertEqual(self.leaf.values([stalemate], chess.WHITE), [0.99])

    def test_batch_order_unsafe_and_duplicates(self):
        boards = [FowBoard(), FowBoard("4k3/8/8/8/8/8/8/P3K3 w - - 0 1"),
                  FowBoard("4k3/8/8/8/8/8/8/3QK3 w - - 0 1"), FowBoard()]
        values = self.leaf.values(boards, chess.WHITE)
        self.assertEqual(len(values), 4)
        self.assertEqual(values[0], values[3])
        self.assertAlmostEqual(values[1], stockfish_leaf.squash(100))  # material for the unsafe board
        self.assertGreater(values[2], 0.6)

    def test_hanging_queen_seen_beyond_material(self):
        # White to move can take the undefended black queen: material says equal, the engine says winning.
        board = FowBoard("4k3/8/8/3q4/8/8/3R4/4K3 w - - 0 1")
        value, = self.leaf.values([board], chess.WHITE)
        self.assertGreater(value, 0.6)


class SearchHookTest(unittest.TestCase):
    def _run(self, leaf_eval, **kwargs):
        board = FowBoard()
        roots = fow_moves(board)
        return search([board], roots, chess.WHITE, random.Random(0), deadline=time.perf_counter() + 5,
                      max_expansions=5, leaf_eval=leaf_eval, **kwargs)

    def test_evaluator_is_called_and_counted(self):
        calls = []

        def fake(boards, side):
            calls.append(len(boards))
            return [0.0] * len(boards)

        result = self._run(fake)
        self.assertGreater(result.leaf_evals, 0)
        self.assertEqual(result.leaf_evals, sum(calls))
        self.assertFalse(result.leaf_failed)

    def test_depth_limit(self):
        seen = []
        result = self._run(lambda boards, side: seen.extend(b.ply() for b in boards) or [0.0] * len(boards),
                           leaf_max_depth=1)
        self.assertEqual(result.leaf_evals, 20)  # root children only
        self.assertEqual(set(seen), {1})

    def test_failure_falls_back_to_material(self):
        def broken(boards, side):
            raise RuntimeError("engine died")

        result = self._run(broken)
        self.assertTrue(result.leaf_failed)
        self.assertEqual(result.leaf_evals, 0)
        self.assertIn(result.move, fow_moves(FowBoard()))


if __name__ == "__main__":
    unittest.main()

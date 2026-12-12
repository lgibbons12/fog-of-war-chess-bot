"""Opening book (bot/opening_book.py) and its use in the hybrid agent (ADR 0037)."""
from __future__ import annotations

import random
import unittest

import chess

from bot.agents import REGISTRY
from bot.opening_book import BLACK_LINES, WHITE_LINES, OpeningBook
from referee import FowBoard, fow_moves, observation


class OpeningBookTests(unittest.TestCase):
    def test_lines_are_legal_in_order_on_an_empty_opponent(self):
        # Each line is playable if the opponent only shuffles a far-away knight.
        for side, lines, shuffle in ((chess.WHITE, WHITE_LINES, ("b8a6", "a6b8")),
                                     (chess.BLACK, BLACK_LINES, ("b1a3", "a3b1"))):
            for _, line in lines:
                board = FowBoard()
                shuffles = 0
                for uci in line:
                    if board.turn != side:
                        board.push(chess.Move.from_uci(shuffle[shuffles % 2]))
                        shuffles += 1
                    move = chess.Move.from_uci(uci)
                    self.assertIn(move, list(fow_moves(board)), f"{line}: {uci}")
                    board.push(move)

    def test_candidates_order_and_closing(self):
        book = OpeningBook(chess.WHITE, random.Random(0), lines=((1.0, ("d2d4", "c1f4")),))
        legal = [chess.Move.from_uci(u) for u in ("d2d4", "e2e4", "g1f3")]
        self.assertEqual([m.uci() for m in book.candidates(legal)], ["d2d4"])
        book.played_move(chess.Move.from_uci("d2d4"))
        self.assertTrue(book.open)
        book.played_move(chess.Move.from_uci("e2e4"))
        self.assertFalse(book.open)
        self.assertEqual(book.exit_reason, "left")
        self.assertEqual(book.candidates(legal), [])

    def test_seeded_choice_is_deterministic(self):
        a = OpeningBook(chess.BLACK, random.Random(5)).line
        b = OpeningBook(chess.BLACK, random.Random(5)).line
        self.assertEqual(a, b)


class BookAgentTests(unittest.TestCase):
    def _first_move(self, name: str, side: chess.Color, seed: int) -> chess.Move:
        board = FowBoard()
        agent = REGISTRY[name](side, 180.0, 2.0, seed, strict=True)
        agent.observe(observation(board, side))
        if side == chess.BLACK:
            board.push(chess.Move.from_uci("e2e4"))
            agent.observe(observation(board, side))
        try:
            return agent.choose_move(180.0)
        finally:
            agent.close()

    def test_first_book_move(self):
        firsts_w = {line[0] for _, line in WHITE_LINES}
        firsts_b = {line[0] for _, line in BLACK_LINES}
        self.assertIn(self._first_move("hybrid_all_book", chess.WHITE, 0).uci(), firsts_w)
        self.assertIn(self._first_move("hybrid_all_book", chess.BLACK, 1).uci(), firsts_b)


if __name__ == "__main__":
    unittest.main()

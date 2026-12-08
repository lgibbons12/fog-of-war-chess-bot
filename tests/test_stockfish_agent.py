"""Unit tests for the Stockfish move pick (bot/agents/stockfish_agent.py), with a fake engine.

The real engine is covered by ``test_stockfish_engine_real`` only when a binary is present.
"""
from __future__ import annotations

import os
import unittest
from unittest import mock

import chess

from bot.agents import stockfish_agent
from bot.agents.stockfish_agent import StockfishAgent
from bot.stockfish_engine import find_binary, win_probability
from referee import FowBoard


class FakeEngine:
    """Scores the side to move by material (centipawns); counts calls."""

    def __init__(self):
        self.calls = 0

    def evaluate(self, fen: str, nodes: int) -> float:
        self.calls += 1
        board = chess.Board(fen)
        values = {chess.PAWN: 100, chess.KNIGHT: 300, chess.BISHOP: 300, chess.ROOK: 500, chess.QUEEN: 900}
        score = 0
        for piece_type, value in values.items():
            score += value * (len(board.pieces(piece_type, board.turn)) - len(board.pieces(piece_type, not board.turn)))
        return float(score)


def make_agent(side=chess.WHITE, **kwargs) -> StockfishAgent:
    """Agent with no real engine (the binary lookup is pointed at a missing file)."""
    with mock.patch.dict(os.environ, {"FOW_STOCKFISH": os.devnull + ".missing"}), \
            mock.patch.object(stockfish_agent, "_ENGINE", None), \
            mock.patch.object(stockfish_agent, "_ENGINE_FAILED", False):
        agent = StockfishAgent(side, 180.0, 2.0, 0, **kwargs)
        agent._engine_thread.join()
    assert agent.engine is None and agent._engine_ready is None
    agent._engine_thread = None
    return agent


class Particle:
    def __init__(self, board, weight):
        self.board, self.weight = board, weight


class TestValue(unittest.TestCase):
    def test_king_capture_is_a_win(self):
        agent = make_agent()
        agent.engine = FakeEngine()
        board = FowBoard("4k3/8/8/8/8/8/8/4R1K1 w - - 0 1")
        self.assertEqual(agent._value(board, chess.Move.from_uci("e1e8"), {}), 1.0)
        self.assertEqual(agent.engine.calls, 0)

    def test_leaving_king_capturable_is_a_loss(self):
        agent = make_agent()
        agent.engine = FakeEngine()
        # The rook on e2 shields our king on e1 from the queen on e8.
        board = FowBoard("4q1k1/8/8/8/8/8/4R3/4K3 w - - 0 1")
        self.assertEqual(agent._value(board, chess.Move.from_uci("e2a2"), {}), 0.0)
        self.assertEqual(agent.engine.calls, 0)

    def test_engine_score_is_negated_for_us(self):
        agent = make_agent()
        agent.engine = FakeEngine()
        board = FowBoard("4k3/8/8/3q4/8/8/8/3QK3 w - - 0 1")
        value = agent._value(board, chess.Move.from_uci("d1d5"), {})  # we win the queen
        self.assertAlmostEqual(value, win_probability(900))


    def test_impossible_position_uses_material(self):
        agent = make_agent()
        agent.engine = FakeEngine()
        # After Nf6-g... : a knight move that gives check while a rook and a bishop already
        # check the black king makes three checkers, which Stockfish is not built for.
        board = FowBoard("4k3/8/8/1B6/8/8/3N4/4R1K1 w - - 0 1")
        move = chess.Move.from_uci("d2f3")  # quiet move: just ensure the normal path still works
        agent._value(board, move, {})
        three = FowBoard("4k3/8/3N4/1B6/8/8/8/4R1K1 w - - 0 1")  # two checkers already
        before = agent.engine.calls
        value = agent._value(three, chess.Move.from_uci("g1g2"), {})
        self.assertEqual(agent.engine.calls, before)  # three checkers after the king move: no engine call
        self.assertAlmostEqual(value, win_probability(100.0 * 11))
        self.assertEqual(agent.sf_fallbacks, 1)


    def test_impossible_piece_counts_use_material(self):
        """Stockfish 19 exits on 'too many pieces' FENs, so they never reach it."""
        agent = make_agent()
        agent.engine = FakeEngine()
        board = FowBoard("4k3/8/8/8/8/8/PPPPPPPP/QQQQKQQ1 w - - 0 1")  # 8 pawns and 6 queens
        value = agent._value(board, chess.Move.from_uci("g1h1"), {})
        self.assertEqual(agent.engine.calls, 0)
        self.assertAlmostEqual(value, win_probability(100.0 * (8 + 54)))
        self.assertTrue(stockfish_agent.counts_ok(FowBoard()))


class TestPick(unittest.TestCase):
    def test_mean_and_worst_combination(self):
        """Move A is great on one board and loses the king on the other; B is solid on both."""
        agent = make_agent(sf_top_k=None, w_mean=0.7)
        agent.engine = FakeEngine()
        a, b = chess.Move.from_uci("d1d5"), chess.Move.from_uci("e1f1")
        safe = FowBoard("4k3/8/8/3q4/8/8/8/3QK3 w - - 0 1")
        # No black queen, and a black rook on e8 that already attacks our king on e1.
        risky = FowBoard("4r1k1/8/8/8/8/8/8/3QK3 w - - 0 1")
        agent._boards = lambda: [Particle(safe, 0.5), Particle(risky, 0.5)]
        agent._sf_start, agent._sf_total, agent._sf_remaining = 0.0, 1e9, 100.0
        roots = [a, b]
        chosen = agent._override_move(a, None, roots, ())
        # On 'risky' our king on e1 is already attacked: both moves are scored there. d1d5
        # leaves it attacked (0); e1f1 escapes. min favors e1f1 enough to win.
        self.assertEqual(chosen, b)
        self.assertTrue(agent.sf_stats["sf_used"])
        self.assertEqual(agent.sf_stats["sf_boards"], 2)

    def test_no_engine_keeps_v7_move(self):
        agent = make_agent()
        move = chess.Move.from_uci("e2e4")
        agent._sf_start, agent._sf_total, agent._sf_remaining = 0.0, 1e9, 100.0
        self.assertEqual(agent._override_move(move, None, [move, chess.Move.from_uci("d2d4")], ()), move)

    def test_low_clock_keeps_v7_move(self):
        agent = make_agent()
        agent.engine = FakeEngine()
        move = chess.Move.from_uci("e2e4")
        agent._sf_start, agent._sf_total, agent._sf_remaining = 0.0, 1e9, 10.0
        self.assertEqual(agent._override_move(move, None, [move, chess.Move.from_uci("d2d4")], ()), move)
        self.assertEqual(agent.engine.calls, 0)

    def test_sampling_is_seeded(self):
        boards = [Particle(FowBoard(), 1.0 / 40) for _ in range(40)]
        picks = []
        for _ in range(2):
            agent = make_agent(sf_boards=5)
            agent._boards = lambda: boards
            picks.append([id(b) for b, _ in agent._sample_boards(())])
        self.assertEqual(picks[0], picks[1])
        self.assertEqual(len(picks[0]), 5)


@unittest.skipIf(find_binary() is None or os.environ.get("FOW_RUN_STOCKFISH") != "1",
                 "needs a Stockfish binary and FOW_RUN_STOCKFISH=1")
class TestRealEngine(unittest.TestCase):
    def test_mate_and_material(self):
        from bot.stockfish_engine import Stockfish
        engine = Stockfish(find_binary())
        try:
            # White to move, mate in one (Qh7#... use back-rank): Ra8#.
            self.assertGreater(engine.evaluate("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", 5000), 5000)
            self.assertLess(engine.evaluate("4k3/8/8/8/8/8/8/q3K3 w - - 0 1", 5000), -500)
        finally:
            engine.close()


if __name__ == "__main__":
    unittest.main()

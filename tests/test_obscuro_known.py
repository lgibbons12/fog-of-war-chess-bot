"""Known-position override of the obscuro agent (Stockfish when few boards remain).

Uses a stub belief so Misty itself is not needed; skips without a bundled Stockfish.
"""
from __future__ import annotations

import random
import types
import unittest

import chess

from bot.agents import obscuro_agent as oa


class _Enum:
    def __init__(self, fens):
        self.fens = fens
        self.size = len(fens)

    def sample_root_fens(self, n, rng):
        return self.fens[:n]


def _agent(fens, side=chess.WHITE):
    agent = oa.ObscuroAgent.__new__(oa.ObscuroAgent)
    agent.side = side
    agent.rng = random.Random(0)
    agent.known_overrides = 0
    agent.strategy = types.SimpleNamespace(_engine=types.SimpleNamespace(enumerator=_Enum(fens)))
    path = oa._stockfish_path()
    if path is None:
        return None
    from bot.uci_engine import UciEngine
    agent._known_engine = UciEngine(path)
    return agent


class KnownPositionTest(unittest.TestCase):
    def test_mates_with_queen_when_board_known(self):
        fen = "7k/8/5K2/8/8/8/8/6Q1 w - - 0 1"
        agent = _agent([fen])
        if agent is None:
            self.skipTest("no bundled Stockfish")
        moves = list(chess.Board(fen).pseudo_legal_moves)
        move = agent._known_position_move(moves, 150.0)
        agent._known_engine.close()
        board = chess.Board(fen)
        board.push(move)
        self.assertTrue(board.is_checkmate(), move)

    def test_declines_without_a_clear_lead(self):
        fen = "7k/8/5K2/8/8/8/8/8 w - - 0 1"
        agent = _agent([fen])
        if agent is None:
            self.skipTest("no bundled Stockfish")
        moves = list(chess.Board(fen).pseudo_legal_moves)
        self.assertIsNone(agent._known_position_move(moves, 150.0))
        agent._known_engine.close()

    def test_declines_with_too_many_boards(self):
        fens = ["7k/8/5K2/8/8/8/8/6Q1 w - - 0 1"] * (oa.KNOWN_MAX_WORLDS + 1)
        agent = _agent(fens)
        if agent is None:
            self.skipTest("no bundled Stockfish")
        moves = list(chess.Board(fens[0]).pseudo_legal_moves)
        self.assertIsNone(agent._known_position_move(moves, 150.0))
        agent._known_engine.close()

    def test_avoids_repeating_a_position(self):
        # KQ vs K far from mate: block every position Stockfish's first choice
        # would create, as if it had been played before; the agent must pick another.
        fen = "8/8/8/3k4/8/8/7Q/K7 w - - 0 1"
        agent = _agent([fen])
        if agent is None:
            self.skipTest("no bundled Stockfish")
        moves = list(chess.Board(fen).pseudo_legal_moves)
        first = agent._known_position_move(moves, 150.0)
        self.assertIsNotNone(first)
        agent._known_seen = {}
        board = chess.Board(fen)
        board.push(first)
        agent._known_seen[oa._position_key(board)] = 2
        second = agent._known_position_move(moves, 150.0)
        agent._known_engine.close()
        self.assertIsNotNone(second)
        self.assertNotEqual(first, second)

    def test_prefers_mate_in_one_over_longer_wins(self):
        # Rook mate in one (Ra8#) next to many winning but slower moves.
        fen = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"
        agent = _agent([fen])
        if agent is None:
            self.skipTest("no bundled Stockfish")
        moves = list(chess.Board(fen).pseudo_legal_moves)
        move = agent._known_position_move(moves, 150.0)
        agent._known_engine.close()
        self.assertEqual(move, chess.Move.from_uci("a1a8"))

    def test_engine_read_has_a_deadline(self):
        # Stockfish never answers on a position where the side not to move is in
        # check; the client must give up after movetime + 1.5 s instead of hanging.
        import time
        path = oa._stockfish_path()
        if path is None:
            self.skipTest("no bundled Stockfish")
        from bot.uci_engine import UciEngine
        engine = UciEngine(path)
        t0 = time.perf_counter()
        lines = engine.analyse("8/8/8/3k4/8/8/8/K6Q w - - 0 1", 100)
        took = time.perf_counter() - t0
        engine.close()
        self.assertLess(took, 20.0)  # includes a cold engine start
        self.assertIsInstance(lines, list)


if __name__ == "__main__":
    unittest.main()

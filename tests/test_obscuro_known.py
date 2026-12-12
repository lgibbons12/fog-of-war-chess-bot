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


if __name__ == "__main__":
    unittest.main()

"""Endgame search regressions for fog-aware replies and clock handling."""
from time import perf_counter
from unittest import TestCase
from unittest.mock import patch

import chess

from bot.agents.fog_endgame_agent import EndgameSettings, FogEndgameSearch, WIN
from referee import FowBoard, fow_moves, observation


class FogEndgameTests(TestCase):
    def test_avoids_stepping_onto_hidden_rook_ray(self):
        board = FowBoard("7k/8/8/8/r3K3/8/8/8 w - - 0 1")
        search = FogEndgameSearch(chess.WHITE, EndgameSettings(), perf_counter() + 3)
        dangerous = chess.Move.from_uci("e4d4")
        self.assertEqual(search.root([board], dangerous), -WIN)
        move, _ = search.choose([board], fow_moves(board), dangerous)
        self.assertNotEqual(move, dangerous)
        self.assertIn(move, fow_moves(board))

    def test_shared_response_cannot_choose_separately_by_world(self):
        boards = [FowBoard("7k/8/8/8/r3K3/8/8/8 w - - 0 1"),
                  FowBoard("7k/8/8/8/4K2r/8/8/8 w - - 0 1")]
        self.assertEqual(observation(boards[0], chess.WHITE),
                         observation(boards[1], chess.WHITE))
        search = FogEndgameSearch(chess.WHITE, EndgameSettings(), perf_counter() + 3)

        def value(board):
            preferred = chess.D3 if board.piece_at(chess.A4) else chess.F3
            return 100 if board.king(chess.WHITE) == preferred else -100

        with patch.object(search, "one_ply", return_value=0), patch.object(
            search, "after_response", side_effect=value
        ):
            self.assertEqual(search.shared_response(boards), -100)

    def test_expired_deadline_falls_back_and_preserves_position(self):
        board = FowBoard("7k/8/8/8/4K3/8/2P5/8 w - - 0 1")
        original = board.fen()
        baseline = chess.Move.from_uci("c2c4")
        search = FogEndgameSearch(chess.WHITE, EndgameSettings(), perf_counter() - 1)
        move, diagnostics = search.choose([board], fow_moves(board), baseline)
        self.assertEqual(move, baseline)
        self.assertEqual(diagnostics["completed"], 0)
        self.assertEqual(board.fen(), original)

"""Tests for bot/opp_model.py (ADR 0058): board rebuild, feature layout, and that features only
depend on hidden enemy pieces plus our own observations (no true-board leakage by construction)."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import chess

from bot import opp_model as om
from referee import FowBoard, observation


def play(moves: list[str], side: chess.Color):
    board = FowBoard()
    mem = om.SquareMemory()
    for i, u in enumerate(moves):
        mem.update(observation(board, side), i)
        board.push(chess.Move.from_uci(u))
    view = observation(board, side)
    mem.update(view, len(moves))
    return board, view, mem


class OppModelTest(unittest.TestCase):
    MOVES = ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "g8f6", "d2d3", "f8c5"]

    def test_board_from_roundtrip(self):
        board, view, _ = play(self.MOVES, chess.WHITE)
        codes = [board.piece_type_at(sq) or 0 if board.color_at(sq) == chess.BLACK else 0 for sq in range(64)]
        rebuilt = om.board_from(view, codes, chess.WHITE)
        self.assertEqual(rebuilt.board_fen(), chess.Board(board.fen()).board_fen())

    def test_features_in_range_and_deterministic(self):
        board, view, mem = play(self.MOVES, chess.WHITE)
        b = chess.Board(board.fen())
        f1 = om.features(b, view, mem, chess.WHITE, len(self.MOVES))
        f2 = om.features(b, view, mem, chess.WHITE, len(self.MOVES))
        self.assertEqual(f1, f2)
        self.assertTrue(all(0 <= i < om.N_FEATURES for i, _ in f1))

    def test_visible_enemy_pieces_do_not_count_as_hidden(self):
        board, view, mem = play(self.MOVES, chess.BLACK)
        b = chess.Board(board.fen())
        hidden_enemy = [sq for sq in chess.SquareSet(b.occupied_co[chess.WHITE]) if view[sq] == "?"]
        pst = [i for i, _ in om.features(b, view, mem, chess.BLACK, len(self.MOVES)) if i < om.OFF_STATUS]
        self.assertEqual(len(pst), len(hidden_enemy))

    def test_model_load_and_score(self):
        board, view, mem = play(self.MOVES, chess.WHITE)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "m.json"
            path.write_text(json.dumps({"version": om.VERSION, "w": [0.5] * om.N_FEATURES}))
            model = om.OppModel.load(path)
            self.assertIsNotNone(model)
            b = chess.Board(board.fen())
            expected = sum(0.5 * v for _, v in om.features(b, view, mem, chess.WHITE, len(self.MOVES)))
            self.assertAlmostEqual(model.score(b, view, mem, chess.WHITE, len(self.MOVES)), expected)
            path.write_text(json.dumps({"version": om.VERSION + 1, "w": [0.0] * om.N_FEATURES}))
            self.assertIsNone(om.OppModel.load(path))


if __name__ == "__main__":
    unittest.main()


class MoveTableTest(unittest.TestCase):
    def test_table_matches_features_without_threats(self):
        import random
        rng = random.Random(0)
        w = [rng.uniform(-1, 1) for _ in range(om.N_FEATURES)]
        for i in range(om.OFF_THREAT, om.OFF_DEV):
            w[i] = 0.0
        moves = ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "g8f6", "d2d3", "f8c5", "e1g1", "d7d6"]
        for side in (chess.WHITE, chess.BLACK):
            board, view, mem = play(moves, side)
            ply = len(moves)
            enemy = not side
            hidden = [sq for sq in range(64) if view[sq] == "?"]
            table = om.move_table(w, view, mem, side, ply)
            diffs = []
            for _ in range(30):   # random hypothetical placements of the hidden enemy pieces
                b = chess.Board(board.fen())
                pieces = [(sq, b.piece_type_at(sq)) for sq in hidden if b.color_at(sq) == enemy]
                for sq, _ in pieces:
                    b.remove_piece_at(sq)
                spots = rng.sample(hidden, len(pieces))
                for (_, pt), sq in zip(pieces, spots):
                    b.set_piece_at(sq, chess.Piece(pt, enemy))
                direct = sum(w[i] * v for i, v in om.features(b, view, mem, side, ply))
                code = lambda sq: 0 if b.piece_at(sq) is None else b.piece_type_at(sq) + (0 if b.color_at(sq) else 6)
                via = sum(table[sq * 13 + code(sq)] for sq in range(64))
                diffs.append(direct - via)
            self.assertLess(max(diffs) - min(diffs), 1e-9, side)


class OmBoardsTest(unittest.TestCase):
    """msf_om1's board choice: n distinct boards of P, the model's top boards first, deterministic."""

    def _agent_after(self, plies: int, seed: int):
        from referee import FowBoard, observation
        from bot.agents import REGISTRY
        from bot.agents.misty_sf_agent import MistySfAgent
        import random
        orig = MistySfAgent._start_engine
        MistySfAgent._start_engine = lambda self: None
        try:
            ag = REGISTRY["msf_om1"](chess.BLACK, 180.0, 2.0, seed)
        finally:
            MistySfAgent._start_engine = orig
        ag.diag = False
        board = FowBoard()
        rng = random.Random(7)
        for _ in range(plies):
            view = observation(board, chess.BLACK)
            ag.observe(view)
            moves = sorted(board.legal_moves, key=lambda m: m.uci())
            move = rng.choice(moves)
            if board.turn == chess.BLACK:
                ag.record(move)
            board.push(move)
        ag.observe(observation(board, chess.BLACK))
        return ag

    def test_om_boards(self):
        ag = self._agent_after(9, seed=3)
        self.assertIsNotNone(ag._om_w, "bot/data/opp_model.json must load")
        self.assertGreater(ag.enum.size, 96)
        boards = ag._om_boards(96)
        fens = [b.fen() for b in boards]
        self.assertEqual(len(fens), 96)
        self.assertEqual(len(set(fens)), 96)
        self.assertTrue(all(b.turn == chess.BLACK for b in boards))
        top, _, scanned = ag.enum._pstate.score_top_k(
            om.move_table(ag._om_w, ag.tracker.current, ag._om_mem, chess.BLACK, ag.ply), 64, 0.0)
        self.assertEqual(scanned, ag.enum.size)
        self.assertEqual(set(fens[:64]), {chess.Board(f).fen() for f in ag.enum._pstate.get_by_index(top)})
        again = self._agent_after(9, seed=3)._om_boards(96)
        self.assertEqual(fens, [b.fen() for b in again])

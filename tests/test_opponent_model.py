"""Step 4: arena data loading and split, the opponent-model scorer, and the feature model.

Fixtures are two real arena replays (team NeuMan, 2026-11-29) in tests/fixtures/arena/.
"""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path
import unittest

import chess

from bot.opponent_model import FEATURES, V2_WEIGHTS, FeatureModel, features
from bot.particles import MODELS
from harness.arena_data import NEUMAN_ID, Game, iter_positions, load_replays, parse_replay, split_by_time
from harness.opponent_score import score_game
from referee import fow_moves

FIXTURES = Path(__file__).parent / "fixtures" / "arena"


def fake_game(i: int, created: str, white_id: str = "a", black_id: str = "b") -> Game:
    return Game(f"g{i:07d}", created, "A", "B", white_id, black_id, ("e2e4",), "1-0", "King capturable")


class ArenaDataTests(unittest.TestCase):
    def test_fixtures_rebuild_exactly(self):
        games, skipped = load_replays(FIXTURES)
        self.assertEqual(skipped, {})
        self.assertEqual(len(games), 2)
        self.assertEqual([g.created_at for g in games], sorted(g.created_at for g in games))

    def test_tampered_board_is_rejected(self):
        replay = json.loads((FIXTURES / "3dp3p2zn.json").read_text())
        bad = copy.deepcopy(replay)
        bad["frames"][5]["board"] = "-" + bad["frames"][5]["board"][1:]
        with self.assertRaises(ValueError):
            parse_replay(bad)
        bad = copy.deepcopy(replay)
        bad["reason"] = "Crashed"
        with self.assertRaises(ValueError):
            parse_replay(bad)

    def test_split_is_by_time_and_pins_neuman(self):
        games = [fake_game(i, f"2026-12-0{1 + i % 5}T00:00:{i % 60:02d}") for i in range(100)]
        games += [fake_game(100 + i, "2026-11-01T00:00:00", white_id=NEUMAN_ID) for i in range(5)]
        fit, held = split_by_time(list(reversed(games)))
        self.assertEqual((fit, held), split_by_time(games))  # independent of input order
        self.assertEqual(len(fit), 80)
        self.assertEqual(len(held), 25)
        self.assertTrue(all(NEUMAN_ID not in (g.white_id, g.black_id) for g in fit))
        newest_fit = max((g.created_at, g.id) for g in fit)
        for g in held:
            if NEUMAN_ID not in (g.white_id, g.black_id):
                self.assertGreaterEqual((g.created_at, g.id), newest_fit)


class ScorerTests(unittest.TestCase):
    def test_uniform_nll_is_mean_log_legal_moves(self):
        games, _ = load_replays(FIXTURES)
        for game in games:
            expected = sum(math.log(len(fow_moves(b))) for b, _, _ in iter_positions(game))
            result = score_game(game, MODELS["uniform"]())
            self.assertEqual(result["missing"], 0)
            self.assertAlmostEqual(result["nll"], expected, places=6)
            self.assertAlmostEqual(result["uniform_nll"], expected, places=6)
            self.assertAlmostEqual(result["top1"], result["uniform_top1"], places=6)


class FeatureModelTests(unittest.TestCase):
    def test_zero_weights_are_uniform(self):
        model = FeatureModel({})
        board = chess.Board()
        moves = list(board.legal_moves)
        self.assertEqual(model.weights(board, moves), [1.0] * len(moves))

    def test_unknown_feature_raises(self):
        with self.assertRaises(KeyError):
            FeatureModel({"not_a_feature": 1.0})

    def test_v2_weights_known_and_positive_finite_on_real_positions(self):
        self.assertTrue(set(V2_WEIGHTS) <= set(FEATURES))
        model = FeatureModel()
        games, _ = load_replays(FIXTURES)
        checked = 0
        for game in games:
            for board, _, _ in iter_positions(game):
                moves = fow_moves(board)
                fen = board.fen()
                for w in model.weights(board, moves):
                    self.assertTrue(w > 0 and math.isfinite(w))
                self.assertEqual(board.fen(), fen)  # features must not change the board
                self.assertEqual(len(features(board, moves[0])), len(FEATURES))
                checked += len(moves)
        self.assertGreater(checked, 1000)

    def test_capture_and_castle_features(self):
        board = chess.Board("r3k2r/8/8/3p4/4P3/8/8/R3K2R w KQkq - 0 1")
        f = dict(zip(FEATURES, features(board, chess.Move.from_uci("e4d5"))))
        self.assertEqual((f["capture"], f["capture_value"], f["advance"]), (1.0, 1.0, 1.0))
        f = dict(zip(FEATURES, features(board, chess.Move.from_uci("e1g1"))))
        self.assertEqual((f["castle"], f["piece_k"], f["capture"]), (1.0, 1.0, 0.0))


class FitTests(unittest.TestCase):
    def test_fit_recovers_known_weights(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("numpy is a dev-only dependency")
        from harness.fit_opponent_model import fit
        rng = np.random.default_rng(0)
        sizes = rng.integers(2, 6, size=2000)
        offsets = np.concatenate([[0], np.cumsum(sizes)[:-1]])
        X = rng.normal(size=(int(sizes.sum()), 3))
        true = np.array([1.0, -2.0, 0.5])
        actual = []
        for o, s in zip(offsets, sizes):
            logits = X[o:o + s] @ true
            p = np.exp(logits - logits.max())
            actual.append(o + rng.choice(s, p=p / p.sum()))
        w, history = fit(X, offsets, np.array(actual), l2=1e-6)
        np.testing.assert_allclose(w, true, atol=0.15)
        nlls = [h["train_nll"] for h in history]
        self.assertTrue(all(b <= a + 1e-12 for a, b in zip(nlls, nlls[1:])))


if __name__ == "__main__":
    unittest.main()

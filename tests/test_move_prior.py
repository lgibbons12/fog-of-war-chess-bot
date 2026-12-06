"""Step 4b Part A tests: the MovePrior interface, FeaturePrior, and the hunter refactor."""
from __future__ import annotations

import json
import math
from pathlib import Path
import unittest
from unittest import mock

import chess

from bot.move_prior import PRIORS, FeaturePrior
from harness.game import play_game
from referee import FowBoard, fow_moves, observation

FIXTURE = Path(__file__).parent / "fixtures" / "hunter_moves.json"


class HunterUnchangedTests(unittest.TestCase):
    def test_hunter_moves_match_pre_refactor_games(self):
        """Spec 4b test 2: 20 games vs particle_ev100 (seeds 0-9, both colors, 200-ply cap)
        replay the move lists recorded before FeaturePrior was split out of HunterAgent."""
        expected = json.loads(FIXTURE.read_text())
        self.assertEqual(len(expected), 20)
        for key, game in expected.items():
            color, seed = key.split(":")
            seed = int(seed)
            white, black = (("hunter", "particle_ev100") if color == "white"
                            else ("particle_ev100", "hunter"))
            with self.subTest(game=key):
                replay = play_game(white, black, seed, seed + 100, max_plies=200)
                self.assertEqual([f["move"] for f in replay["frames"][1:]], game["moves"])
                self.assertEqual((replay["result"], replay["reason"]), (game["result"], game["reason"]))


class FeaturePriorTests(unittest.TestCase):
    def test_scores_finite_one_per_move_in_harness_games(self):
        """Spec 4b test 3a: every decision in 50 hunter games gets one finite score per legal move."""
        original = FeaturePrior.scores
        calls = []

        def checked(prior, rights, moves):
            result = original(prior, rights, moves)
            calls.append(len(moves))
            assert len(result) == len(moves), (len(result), len(moves))
            assert all(math.isfinite(s) for s in result), result
            return result

        with mock.patch.object(FeaturePrior, "scores", checked):
            for seed in range(25):
                play_game("hunter", "random", seed, seed + 1000, max_plies=200, record_frames=False)
                play_game("random", "hunter", seed + 1000, seed, max_plies=200, record_frames=False)
        self.assertGreater(len(calls), 500)  # hunter beats random fast: 623 decisions (verified)

    def test_castling_scores_highest_when_legal(self):
        """Spec 4b test 3b: after 1.e4 e5 2.Nf3 Nc6 3.Bc4 Bc5, White's top-scored move is O-O."""
        board = FowBoard()
        for uci in ("e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5"):
            board.push_uci(uci)
        prior = PRIORS["features"](chess.WHITE)
        prior.observe(observation(board, chess.WHITE))
        moves = list(fow_moves(board))
        self.assertIn(chess.Move.from_uci("e1g1"), moves)
        scores = prior.scores(board.castling_rights, moves)
        self.assertEqual(moves[max(range(len(moves)), key=scores.__getitem__)], chess.Move.from_uci("e1g1"))

    def test_deterministic_and_sees_only_observations(self):
        """Two priors fed the same observations give identical scores; scores before observe raise."""
        board = FowBoard()
        board.push_uci("e2e4")
        obs = observation(board, chess.BLACK)
        moves = list(fow_moves(board))
        a, b = FeaturePrior(chess.BLACK), FeaturePrior(chess.BLACK)
        with self.assertRaises(RuntimeError):
            a.scores(board.castling_rights, moves)
        for prior in (a, b):
            prior.observe(obs)
        self.assertEqual(a.scores(board.castling_rights, moves), b.scores(board.castling_rights, moves))

    def test_unknown_feature_raises(self):
        with self.assertRaises(KeyError):
            FeaturePrior(chess.WHITE, {"not_a_feature": 1.0})


if __name__ == "__main__":
    unittest.main()

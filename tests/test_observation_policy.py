import unittest
from pathlib import Path

import chess

from bot.agents import REGISTRY
from bot.observation_policy import ObservationPolicy, move_features
from referee import FowBoard, fow_moves, observation


class ObservationPolicyTests(unittest.TestCase):
    def test_probability_matches_visible_inputs_and_is_normalized(self):
        boards = []
        for reply in ("a7a5", "a7a6"):
            board = FowBoard()
            for move in ("g1f3", reply):
                board.push_uci(move)
            boards.append(board)
        first, second = boards
        menu = fow_moves(first)
        self.assertEqual(menu, fow_moves(second))
        view = observation(first, chess.WHITE)
        self.assertEqual(view, observation(second, chess.WHITE))

        preferred = chess.Move.from_uci("d2d4")
        policy = ObservationPolicy({"last_move:g1f3:d2d4": 3.0})
        probabilities = policy.weights(first, menu)
        self.assertEqual(probabilities, policy.weights(second, menu))
        self.assertAlmostEqual(sum(probabilities), 1)
        self.assertGreater(min(probabilities), 0)
        self.assertEqual(menu[probabilities.index(max(probabilities))], preferred)

    def test_view_delta_is_a_feature(self):
        board = FowBoard()
        for move in ("e2e4", "d7d5"):
            board.push_uci(move)
        view = observation(board, chess.WHITE)
        board.pop()
        previous = observation(board, chess.WHITE)
        features = move_features(view, previous, chess.WHITE, 2, ("e2e4",),
                                 chess.Move.from_uci("e4d5"))
        self.assertIn("target_change:p:?:p", features)

    def test_full_board_features_are_added_for_move_scoring(self):
        board = FowBoard()
        move = chess.Move.from_uci("e2e4")
        features = move_features(observation(board, chess.WHITE),
                                 observation(board, chess.WHITE),
                                 chess.WHITE, 0, (), move, board)
        self.assertIn("source:p:e2", features)
        self.assertIn("target_square:p:e4", features)
        self.assertIn("check:False", features)

    def test_registered_candidate_loads_weights(self):
        candidate = REGISTRY["msf_om2tg_hidden_tree_observation"](chess.BLACK, 180, 2, 0)
        self.assertGreater(len(candidate._history_prior.coefficients), 100)
        baseline = REGISTRY["msf_om2tg_hidden_tree"](chess.BLACK, 180, 2, 0)
        self.assertIsNone(baseline._history_prior)

    def test_expanded_candidate_loads_its_own_checkpoint(self):
        factory = REGISTRY["msf_om2tg_hidden_tree_observation_expanded"]
        expanded = factory(chess.BLACK, 180, 2, 0)
        model_path = Path(__file__).resolve().parent.parent / "bot" / "data" / "observation_policy_expanded.json.gz"
        expected = ObservationPolicy.load(model_path)
        original = REGISTRY["msf_om2tg_hidden_tree_observation"](chess.BLACK, 180, 2, 0)
        self.assertEqual(expanded._history_prior.coefficients, expected.coefficients)
        self.assertNotEqual(expanded._history_prior.coefficients, original._history_prior.coefficients)

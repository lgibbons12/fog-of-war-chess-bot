"""Tests for early stopping (harness.sequential) and replay quizzes (harness.replay_quiz)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import chess

from harness.game import play_game
from harness.match import run_match_pairs
from harness.replay_quiz import classify, judge, load_games, quiz_game
from harness.sequential import StopRule, decide, simulate, sprt_llr
from referee import FowBoard


class SequentialTest(unittest.TestCase):
    def test_no_decision_before_min_pairs(self):
        self.assertIsNone(decide([1.0] * 9 + [0.5], StopRule("sprt", min_pairs=20)))

    def test_sprt_accepts_h1_on_clear_wins(self):
        scores = [1.0, 0.75, 1.0, 1.0, 0.5, 1.0, 1.0, 0.75, 1.0, 1.0, 1.0, 0.75]
        self.assertIn("H1", decide(scores, StopRule("sprt")))

    def test_sprt_accepts_h0_on_clear_losses(self):
        scores = [0.0, 0.25, 0.0, 0.0, 0.5, 0.0, 0.0, 0.25, 0.0, 0.0, 0.0, 0.25]
        self.assertIn("H0", decide(scores, StopRule("sprt")))

    def test_zero_variance_never_stops(self):
        self.assertEqual(sprt_llr([0.5] * 50, 0.5, 0.6), 0.0)
        self.assertIsNone(decide([0.5] * 50, StopRule("sprt")))

    def test_ci_rule_directions(self):
        self.assertIn("A better", decide([1.0, 0.75] * 10, StopRule("ci")))
        self.assertIn("A worse", decide([0.0, 0.25] * 10, StopRule("ci")))

    def test_simulation_false_positive_rate_is_small(self):
        result = simulate(StopRule("sprt"), 0.5, 100, runs=300)
        self.assertLess(result["H1/better"], 0.12)

    def test_match_stops_early_and_independently_of_workers(self):
        rule = StopRule("sprt", min_pairs=5)
        one = run_match_pairs("random", "baseline", 40, 0, workers=1, stop=rule)
        two = run_match_pairs("random", "baseline", 40, 0, workers=2, stop=rule)
        self.assertLess(len(one), 80)
        key = lambda games: [(g.pair, g.a_color, g.result, g.plies) for g in games]
        self.assertEqual(key(one), key(two))
        self.assertIn("H0", one.stop_reason)


class ReplayQuizTest(unittest.TestCase):
    def test_judge_flags_hanging_queen_and_king(self):
        board = FowBoard("4k3/8/8/4p3/8/8/8/3QK3 w - - 0 1")
        hang = judge(board, chess.Move.from_uci("d1d4"), chess.WHITE)
        self.assertTrue(hang["queen"])
        self.assertEqual(hang["hang"], 9)  # pawn takes the undefended queen
        board = FowBoard("4k3/8/8/8/8/8/4r3/3QK3 w - - 0 1")
        self.assertTrue(judge(board, chess.Move.from_uci("d1d2"), chess.WHITE)["king"])
        self.assertFalse(judge(board, chess.Move.from_uci("e1e2"), chess.WHITE)["king"])

    def test_quiz_runs_on_a_lost_game(self):
        replay = play_game("random", "baseline", 1, 2, record_frames=True)
        self.assertEqual(replay["result"], "0-1")
        moves = [f["move"] for f in replay["frames"][1:]]
        thinks = ".".join("1" for _ in moves)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "games.txt"
            path.write_text(f"g1|t|W|baseline|1|0-1|K|{' '.join(moves)}|{thinks}\n"
                            f"g2|t|B|baseline|1|0-1|K|{' '.join(moves)}|{thinks}\n")
            games = load_games([str(path)])
        self.assertEqual([g["id"] for g in games], ["g1"])  # g2 was a win for us
        row = quiz_game(("random", games[0], 3, 0))
        self.assertIsNone(row["error"])
        self.assertEqual(len(row["quiz"]), min(3, (len(moves) + 1) // 2))
        self.assertEqual(row["quiz"][-1]["ply"], row["final_ply"])
        self.assertTrue(row["quiz"][-1]["real_judge"]["king"])
        verdict = classify(row)
        self.assertIn("escape", verdict)


if __name__ == "__main__":
    unittest.main()

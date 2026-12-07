"""Regression tests for visibility labels and team-version backoff."""
from __future__ import annotations

from pathlib import Path
import unittest

from harness.arena_data import load_replays
from harness.scout_opponents import Decision, decisions, evaluate, fit_profile, summarize


class ScoutOpponentsTests(unittest.TestCase):
    def test_replay_diagnostics_separate_known_choices_from_hidden_losses(self):
        games, skipped = load_replays(Path(__file__).parent / "fixtures" / "arena")
        self.assertEqual(skipped, {})
        report = summarize([row for game in games for row in decisions(game)])
        self.assertEqual(report["positions"], 3)
        self.assertEqual(report["visibly_unsafe_replies"], 0)
        self.assertEqual(report["unrecognized_king_exposures"], 2)

    def test_new_versions_back_off_to_training_only_pooled_rate(self):
        def row(game_id: str, version: int, safe: bool) -> Decision:
            return Decision(game_id, "team", "Team", version, 4, 2, 1, safe, safe, "none",
                            False, True, False, False)

        fitted = fit_profile([row("training", 1, True)])
        self.assertAlmostEqual(fitted["pooled"]["reply_safety"], 2 / 3)
        self.assertAlmostEqual(fitted["pooled"]["capture_take"], 2 / 3)
        self.assertGreater(fitted["teams"]["team"]["versions"]["1"]["reply_safety"], 2 / 3)
        held_out = evaluate([row("held-out", 2, False)], fitted)
        self.assertEqual(held_out["positions_with_version_support"], 0)
        self.assertEqual(held_out["scores"]["pooled"], held_out["scores"]["team_version"])
        self.assertEqual(evaluate([row("held-out", 2, False)], fitted, capture=True)["positions"], 0)


if __name__ == "__main__":
    unittest.main()

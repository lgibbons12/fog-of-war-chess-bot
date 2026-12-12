"""scripts/azure_match.py keeps its own copy of the harness scoring; check it matches."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import random
import sys
import unittest

from harness import stats
from harness.match import GameSummary

SPEC = importlib.util.spec_from_file_location(
    "azure_match", Path(__file__).resolve().parent.parent / "scripts" / "azure_match.py")


def load():
    module = importlib.util.module_from_spec(SPEC)
    sys.modules["azure_match"] = module  # dataclasses look up their module
    SPEC.loader.exec_module(module)
    return module


class ScoringCopyTest(unittest.TestCase):
    def test_same_scores_as_harness_stats(self):
        azure_match = load()
        rng = random.Random(0)
        for n in (0, 1, 7, 200):
            harness_rows = [GameSummary(i // 2, rng.choice(["white", "black"]),
                                        rng.choice(["1-0", "0-1", "1/2-1/2", "*"]), "r", rng.randrange(1, 300),
                                        rng.random(), rng.random()) for i in range(n)]
            copies = [azure_match.GameSummary(**s.__dict__) for s in harness_rows]
            self.assertEqual(azure_match.score_with_ci(copies), stats.score_with_ci(harness_rows))
            self.assertEqual(azure_match.wdl(copies), stats.wdl(harness_rows))
            self.assertEqual([azure_match.a_moves(s) for s in copies], [stats.a_moves(s) for s in harness_rows])


if __name__ == "__main__":
    unittest.main()

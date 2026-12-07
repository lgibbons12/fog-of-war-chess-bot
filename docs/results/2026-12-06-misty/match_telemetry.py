"""Extract Misty's search telemetry from the local harness replays."""
from __future__ import annotations

import csv
import json
from pathlib import Path
import sys

VARIANTS = {"fixed": "misty_fixed", "core": "misty_core", "scout": "misty"}
FIELDS = ("decision_seconds", "budget_seconds", "belief_worlds", "belief_truncated",
          "belief_depleted", "search_worlds", "search_depth", "search_expansions",
          "search_nodes", "search_iterations", "search_timed_out", "scout_infosets")


def main() -> None:
    """Write one CSV row per Misty decision, without board state or observations."""
    writer = csv.writer(sys.stdout)
    writer.writerow(("agent", "seed", "pair_and_color", "ply", *FIELDS))
    for kind, variant in VARIANTS.items():
        directory = Path("replays") / f"misty-{kind}-gate"
        for path in sorted(directory.glob("seed*/*.json")):
            replay = json.loads(path.read_text())
            for frame in replay["frames"]:
                decision = frame["decision"] or {}
                if "search_depth" in decision:
                    writer.writerow((variant, path.parent.name.removeprefix("seed"), path.stem,
                                     frame["ply"], *(decision.get(field) for field in FIELDS)))


if __name__ == "__main__":
    main()

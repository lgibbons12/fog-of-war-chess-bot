# Hidden-attacker replay test

The conservative defense corrected four of nine target mistakes and kept all four prior saves. On 12 additional arena games it prevented four immediate losses and introduced zero. Both defenses were tested as move filters in the replay harness.

After the opening, both filters use the existing enemy-piece possibility tracker, updated from observations and historical own moves. The conservative filter changes Misty's choice only when that choice has an exposure and a legal alternative has zero known or possible attackers. The minimum-exposure filter first avoids known attackers and then minimizes the number of possible attacking squares. Ties preserve Misty's choice when possible, then favor visible material and UCI order.

| Verified result | Original Misty | Conservative | Minimum exposure |
|---|---:|---:|---:|
| Nine target losses avoided | 0 | 4 | 5 |
| Four prior saves preserved | 4 | 4 | 3 |
| Avoidable immediate losses on 331 eligible original decisions | 13 | 8 | 14 |
| Avoidable immediate losses on 298 eligible additional decisions | 16 | 12 | 9 |
| Newly introduced losses on additional decisions | — | 0 | 1 |

In the original 14 games the conservative filter changed 40 of 336 moves. The five remaining target losses all came against In Pawn Sight. In each case the hidden board had a safe move, but the tracker found a possible attack for every legal choice. Three occurred in the same game. On the additional games the conservative filter changed 21 of 302 moves. Immediate safety cannot establish whether those changes improve full-game results.

From the repository root run `python3 -m harness.misty_guard_test`. The original 336 choices come from the frozen [field evaluation](../2026-12-06-arena-field/README.md). The 12 additional games were the next three eligible games per color for 441A and In Pawn Sight in that snapshot. Knight Vision had no additional eligible games. Seed 31, Apple M5 Pro, Python 3.12.1. Wall-clock search can vary on reruns of the additional games. Each filter receives the same proposal on a given turn. The harness checks legality and scores the resulting board with the referee before advancing along the historical line. All 638 decisions passed the legality checks. [Scored moves](decisions.jsonl.gz)

Validation command: `python3 -m pytest -q tests/test_safety.py tests/test_possibility.py tests/test_misty_agent.py` (29 passed).

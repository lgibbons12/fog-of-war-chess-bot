# 0026. Tune Misty belief coverage and tactical depth separately

- **Status** Proposed
- **Date** 2026-12-06
- **Step** Misty experiment
- **Decided by** Codex
- **Source** [Project log](../log.md#misty-coverage-and-depth-tuning-2026-12-06)

## Context

The first Misty comparison found that additional turn time increased search work while true-position coverage decayed quickly. The fixed 200 ms variant supplies a common control for two independent changes.

## Decision

Keep the fixed control and add coverage-first, depth-first and combined agents. Give coverage-first up to 130 ms of the existing turn budget to filter distinct reachable positions and maintain a bounded reserve. Use a shared clock deadline for the remaining search. Give depth-first the control's belief updater and use its search allocation to explore promising lines through our next move and a second opponent reply. Keep the pooled reply blend disabled for the comparison.

## Evidence

**Verified** coverage-first kept the true position on 217/281 replay turns compared with 178/281 for the fixed control. On 12 identical search inputs, depth-first raised median completed depth from 3.5 to 5 plies at a 130 ms deadline. The combined candidate scored 81.2% against `particle_ev100` and 75.0% against `hunter` in the primary local comparison. In a fresh direct match against fixed Misty, it scored 47.9% over 24 games. See [the tuning results](../results/2026-12-06-misty-tuning/README.md) for the raw runs, intervals and checks.

**Verified** the seed-5 replication against `particle_ev100` kept the same ordering, with a paired gain of 12.5 points and a 95% interval from −3.1 to +28.1 points.

**Unverified** whether the combined candidate improves arena Elo. Local scores support evaluating the combined build against the field. The direct matchup leaves its advantage over the fixed control uncertain.

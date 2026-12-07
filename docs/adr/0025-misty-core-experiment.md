# 0025. Run Misty as an independent arena candidate

- **Status** Proposed
- **Date** 2026-12-06
- **Step** Misty experiment
- **Decided by** Codex
- **Source** [Project log](../log.md#misty-core-experiment-2026-12-06)

## Context

The Misty experiment requires deeper fog-aware trees and a way to test whether tendencies in completed games help against the current field. The arena shares only a clock and the player's observations at runtime. The submitted bot runs offline.

## Decision

Adapt Misty's observation-consistent enumeration and one-sided PCFR+ to the MIT referee. Bound the belief set, tree growth and wall time. Use the last complete search pass and a visible-safety fallback. Fit two reply tendencies offline from chronological public data. Blend their pooled distribution into opponent strategy at 20% and allow a team-version override for known local matchups. Measure the fixed-clock, adaptive-clock and scout versions separately.

## Alternatives considered

Misty's full engine uses its own fog and terminal rules, a Rust extension and a Stockfish process. Reusing the Python core leaves a smaller offline submission and keeps the referee authoritative. A per-team policy would need the opponent's identity, which the live protocol does not supply.

## Evidence

**Verified** the adaptive search reached a median six plies versus five for the 0.20-second baseline among searched turns. In the 12 games per variant against `particle_ev100`, the fixed-clock version scored 0.792, the adaptive core 0.708 and the pooled-profile variant 0.375. Replay coverage degraded as the fog widened. See [the results](../results/2026-12-06-misty/README.md) for seeds, intervals, timing and scouting evaluation.

**Unverified** whether search depth or scouting improves play against the live field. The prototype is available as an experimental package for review.

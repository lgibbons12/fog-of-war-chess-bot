# 0033. Don't raise the β = 10 agent to 128 particles on its own

- **Status:** Accepted (AJ shelved the variant, Dec 7)
- **Date:** 2026-12-07
- **Step:** 4b
- **Decided by:** Claude Code (experiment requested by AJ)
- **Source:** project files `step4b-b10-n128/` (results and patch, not merged); Part B commit `c9a66b8`

## Context

The Part B β sweep picked β = 10 (`particle_ev100_prior10`). The arena belief check found ~4 particle collapses per game, so AJ asked whether more particles (128 instead of 64) help, both alone and with the danger scouts of ADR 0035. This ADR covers the 128-alone variant; the scouts variant is tested in a sibling run.

## Decision

Keep β = 10 at n = 64. Register `particle_ev100_prior10_n128` as an exploratory agent only (not the arena agent).

## Alternatives considered

- **Ship n = 128:** no measurable gain and about twice the think time (evidence below).
- **n = 128 with 16 scouts:** evaluated separately (ADR 0035 follow-up); not decided here.

## Evidence

- **verified:** n128 vs β10 head to head, 200 pairs × seeds 3–5: 0.503 [0.475, 0.531].
- **verified:** vs hunter, same seeds: n128 0.609 [0.581, 0.636], β10 0.621 [0.593, 0.648]; paired Δ −0.012 [−0.031, +0.008] over 600 pairs.
- **verified:** 0 errors. Max think 617 ms vs 286 ms (2.2×), mean ~1.7×, above the spec's 1.5× limit.
- **assumed:** the arena clock would tolerate the extra time (v1 ended all 30 arena games with ≥195 s left).

## Consequences

More particles alone are not the fix for belief collapse; any gain must come from where particles are placed (scouts) or from the decision rule. Matches the Step 3 ablation, where n = 128 was not significantly better than n = 64 for v1 (+0.015 [−0.006, +0.037]) (`docs/results/2026-11-27-step3-ablations`).

## Update (Dec 7, consolidation)

Drafted as ADR 0027 on its own branch; renumbered to 0033 because PR 3 already uses 0027. AJ shelved the variant on Dec 7 at about 1:36 AM ET. `particle_ev100_prior10_n128` is not registered on the consolidated branch.

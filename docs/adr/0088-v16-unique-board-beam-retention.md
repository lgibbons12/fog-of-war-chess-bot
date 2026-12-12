# 0088. Unique-board beam retention for the expanded tree prior

- **Status:** Proposed
- **Date:** 2026-12-10
- **Step:** V16 experimental
- **Decided by:** Claude Code
- **Source:** `docs/log.md` Dec 10 true-state retention section

## Context

The expanded observation policy improves move prediction, but retaining
ranked histories can keep many histories for the same board and rules
state. The true-state ranking experiment asked whether de-duplicating
board placements can improve true-position retention under fixed beams.

## Decision

Register `msf_om2tg_hidden_tree_observation_unique` as a non-default
candidate. It loads the 649-game expanded policy and, after each belief
advance, keeps the highest-weight history for each board key
`(position_key, halfmove_clock)`, fills no additional duplicate slots,
and renormalizes. Keep the existing top-retention agent as the control.

## Alternatives considered

- **Top retention:** retained as the control and used everywhere by default.
- **Board-mass retention:** development and validation both beat top
  retention, but unique retention had the higher validation coverage and
  better exact-history preservation.
- **Diverse and systematic retention:** lower or less consistent
  held-out top-six gains in development.

## Evidence

**Verified** on 40 development and 22 fixed-game validation replays.
At width 432, mean true-board top-six rates were 0.5597 for
`expanded-top`, 0.5852 for `expanded-mass`, and 0.5966 for
`expanded-unique`. Both finalist intervals exceeded zero against
`expanded-top`. Full experiment records and commands are in
[2026-12-10-true-state-ranking](../results/2026-12-10-true-state-ranking/README.md).

**Verified follow-up:** widths 864 and 1296 reproduced the unique-board
advantage on the 22-game validation fold. Top-six rates were 0.5994 at
864 and 0.6023 at 1296 for `expanded-unique`, versus 0.5597 and 0.5710
for `expanded-top`. These are offline belief-retention measurements, not
live win-rate evidence.

## Consequences

The candidate can be packaged or replayed without changing the default
launcher. Live match strength and clock behavior remain unverified.

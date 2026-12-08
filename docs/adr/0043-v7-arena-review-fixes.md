# 0043. v7 arena review: fixes proposed for every candidate

- **Status:** Proposed
- **Date:** 2026-12-08
- **Step:** post-4b experiments (arena review)
- **Decided by:** Claude Code (review asked for by AJ)
- **Source:** `docs/results/2026-12-08-v7-review/`

## Context

v7 went 9-0-15 on the arena, losing all 9 games to teams rated 1487 or higher, while it and later candidates scored
well locally against our own bots.

## Decision

Propose these changes, in priority order, for whichever candidate is live next:
1. A hidden-check override from the possibility tracker (worst case decides king safety, as in the original design principle).
2. A value for "king capturable" strictly below any lost-but-legal position in Stockfish-scored agents.
3. Keep enemy pieces last seen on now-hidden squares in the safety check.
4. Spend the unused clock (all versions finish with 150 to 190 s).
5. For misty_sf: no saturating win-probability score once winning, and a penalty for repeated positions.

## Alternatives considered

- **Judge candidates only by local matches against v7:** rejected as the main signal. sf_all scored 0.95 vs v7
  locally and lost on the arena in v7's way.

## Evidence

Verified (README §1–3): 91% of material lost in v7's losses went to unseen pieces; 11/15 losses ended in an unseen
check, 9 with no escape left; replay quiz (seed 0, one seed): earlier blunders fixed 10/33 (v7), 17 (sf_all),
16 (deep_book), 14 (sf-leaf); sf_all chose king moves into check in a lost endgame 6 times in one game.

## Consequences

Each fix needs its own match test before upload; the quiz is a pre-screen only (ADR 0031).

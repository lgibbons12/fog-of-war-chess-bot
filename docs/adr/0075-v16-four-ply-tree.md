# 0075. Deepen two V16 tree candidates to four plies

- **Status:** Proposed
- **Date:** 2026-12-09
- **Step:** V16 experiment
- **Decided by:** Claude Code

## Decision

After the three-ply pass, search the original V16 move and the strongest
completed challenger for an additional ply. For each group sharing our
observations, deepen up to three of our highest-scoring continuations.
Predict the fourth-ply reply from the opponent's updated private history.
Reuse the belief and prediction caches, and adopt the deeper comparison
only when both roots return values within the extra 650 ms. The existing
margin and safety checks still apply.

## Evidence

**Verified:** two opening timing cases completed both four-ply roots.
**Unverified:** middle-game completion rates and playing strength.
[Timing and tests](../results/2026-12-09-v16-four-ply/README.md).

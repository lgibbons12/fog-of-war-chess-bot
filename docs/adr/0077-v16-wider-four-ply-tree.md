# 0077. Spend V16's deepening budget on four-ply breadth

- **Status:** Proposed
- **Date:** 2026-12-09
- **Step:** V16 experiment
- **Decided by:** Claude Code

## Decision

Set the default depth back to four. Use the one-second deepening budget
for up to four roots and up to five third-ply continuations per observation
group. Search the baseline first and challengers in descending three-ply
score order. Use four-ply scores only if the baseline and the strongest
three-ply challenger both complete. Include any additional challengers that
finish at that depth. Preserve V16's improvement margin and safety checks.

## Evidence

**Verified:** 33 targeted tests passed, including a case where a lower-ranked
three-ply challenger won after all four roots were compared at four plies.
A local referee smoke test completed four roots on an opening turn and chose
Nf6 over d5. **Unverified:** full-game strength and completion rate.

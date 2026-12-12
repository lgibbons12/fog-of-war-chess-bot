# 0079. Prioritize likely V16 moves and score leaves with Stockfish

- **Status:** Proposed
- **Date:** 2026-12-09
- **Step:** V16 experiment
- **Decided by:** Claude Code

## Decision

Keep the two-ply screen, then queue each challenger at the next depth.
Rank queue entries by a relative likelihood heuristic combining their latest
same-depth advantage and V16's original scores. Discount repeated promotions
so close competitors can get search time. Give promising moves another
entry at the next depth after each completed comparison, with no fixed
depth limit. Reuse the baseline result at each depth, cached opponent
predictions, and previously simulated moves. Recursively group by private
observations at each decision and deepen up to two continuations per group.

The turn keeps the 1,000-ply and wall-clock limits. The deepest completed
same-depth comparison decides the candidate, subject to the existing margin
and safety checks. Use cached 64-node Stockfish scores for nonterminal
positions, converted to the existing tree scale from the requested side's
perspective. Keep exact referee outcomes and the existing material fallback
for positions Stockfish cannot score or when it is unavailable. Stop on
the deadline and discard an interrupted UCI response.

## Evidence

**Verified:** targeted tests cover promotion past four plies, retention of
completed comparisons under budget exhaustion, reuse of simulated moves,
and the Stockfish deadline. **Unverified:** arena strength and depth
distribution in full games. [Local results](../results/2026-12-09-v16-priority-stockfish/README.md).

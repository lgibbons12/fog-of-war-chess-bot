# 0087. Evaluate an observation-conditioned move prior for the opponent tree

- **Status:** Proposed
- **Date:** 2026-12-10
- **Step:** V16 opponent-tree experiment
- **Decided by:** Claude Code
- **Source:** [Tree prior replay results](../results/2026-12-10-tree-priors/README.md)

## Context

In game fk4l4bkj the opponent tree dropped the true position while applying the capture prior to quiet opening moves. Its widest reconstruction ran out of compatible histories before the losing move. The current tree keeps 48 histories and can retry at 144 or 432.

## Decision

Add an opt-in tree agent using a conditional softmax policy over the mover's legal moves. Its inputs are the current and preceding fog views, the mover's last two actions, and the turn index. Fit L2-regularized coefficients on public replays and reserve 5% of probability mass for a uniform distribution over the legal menu. Use the policy when updating and rebuilding the root belief. The tree's opponent reply scoring and the default registry entry retain the capture prior.

## Evidence

**Verified.** The chronological holdout is disjoint by game ID. The replay experiment reports rank and coverage at matched widths. See the [results](../results/2026-12-10-tree-priors/README.md) for counts, commands, and scope.

## Consequences

The candidate adds a compressed weight file and uses the existing tree time budget. The fixed-width replay isolates the ranker's effect. Arena time-budget performance and head-to-head strength remain unverified.

### Dec 10 update — Expanded checkpoint

Register the expanded checkpoint as an additional opt-in agent, using the same preflight and safety logic. Keep the capture and original observation-policy agents available for comparisons. The expanded checkpoint improved deadline-free rank and move prediction. Local deadline-limited results were mixed through ply 32, so the expanded policy remains a candidate for match evaluation. See the [timed check and package](../results/2026-12-10-tree-prior-expanded/README.md).

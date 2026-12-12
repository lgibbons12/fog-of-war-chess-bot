# 0073. Search sparse endings with shared observation-based replies

- **Status:** Proposed
- **Date:** 2026-12-09
- **Step:** 4
- **Decided by:** Claude Code (experimental implementation)
- **Evidence:** [Endgame study](../results/2026-12-09-v16-endgame/README.md)

Use a bounded four-ply extension on sparse, clock-healthy endings.
Retain distinct tactical boards, group possible continuations by the
bot's observations, and require the same response within each group.
Choose the search configuration with a game-disjoint training fit and
evaluate it alongside a deeper Stockfish comparator. The incumbent
choice is available throughout search and covers an expired budget.

The fit picked two worlds, four own candidates and three opponent replies.
After it introduced an immediate loss, the experimental agent gained a
larger-board safety veto on overrides. The guarded variant passed the
immediate-loss checks in the held-out replay set but lost a trailing
continuation sooner than the incumbent. Leave it registered for experiments
pending stronger game-level evidence.

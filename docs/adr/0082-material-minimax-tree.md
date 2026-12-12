# 0082. Use material-only information-set minimax in the V16 tree

- **Status:** Proposed
- **Date:** 2026-12-09
- **Step:** V16 experiment
- **Decided by:** Claude Code

## Decision

Use referee terminal outcomes when a branch ends. At nonterminal leaves,
evaluate only the material difference from the root side's perspective with
the existing piece values and bounded `tanh` scale. Do not add static exchange,
Stockfish, or capture bonuses to tree leaves.

At every opponent information set, enumerate the common legal actions and
choose the action with the minimum weighted value for the root side. At every
root-side information set, choose the action with the maximum weighted value.
Average only across worlds after the acting side has selected its common
information-set action. Tie-break opponent actions by UCI for deterministic
replays. The two-ply screen uses the same opponent minimizer as deeper passes.

## Evidence

**Verified:** 18 focused tree tests and 51 native targeted tests pass. A
minimax regression confirms the selected opponent action has the minimum
material value across its compatible worlds. Both color smoke games completed
without protocol failures.

## Consequences

This makes the search adversarial at each information set. It can choose a
reply that is less likely under the old capture prior when that reply is worse
for us. Material-only leaves are faster and easier to interpret, but they omit
positional and engine-specific evaluation.

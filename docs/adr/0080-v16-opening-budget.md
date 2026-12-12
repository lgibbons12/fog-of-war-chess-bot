# 0080. Search opening roots broadly and raise V16's later budget

- **Status:** Proposed
- **Date:** 2026-12-09
- **Step:** V16 experiment
- **Decided by:** Claude Code

## Decision

Register `msf_om2tg_hidden_tree_opening` alongside the preceding bot.
On its first three turns, use a ten-second analysis window and prioritize
the same depth for all legal roots before promoting to the next depth.
The opening uses the existing bounded beliefs and continuation selection.
From turn four, run the priority queue with a shared five-second analysis
window or a cap of 5,000 simulated moves, whichever comes first. Budget
V16's initial scorer within that window and reserve time for safety.
Score opening moves through the tree rather than the book. Use the
existing low-clock fallback below eight seconds.

## Evidence

[Local match and diagnostics](../results/2026-12-09-v16-opening-budget/README.md).

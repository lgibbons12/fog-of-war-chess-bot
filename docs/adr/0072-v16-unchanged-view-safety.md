# 0072. Recheck king safety after fully hidden opponent moves

- **Status:** Proposed
- **Date:** 2026-12-09
- **Step:** 4
- **Decided by:** Claude Code (proposed experiment)
- **Evidence:** [Replays and local comparison](../results/2026-12-09-v16-hidden-safety/README.md)

## Context

NeuMan v16 lost 12 of 32 completed games in the Dec 9 snapshot. In 10
losses the last opponent move left NeuMan's observation identical.
The median loss ended with 139 seconds left. v16 advances its belief
on these turns, but its ordinary move scores and soft veto can still
favor a move exposed to a hidden rook or queen.

## Proposed experiment

Spend extra time on a second check on unchanged-view scored turns with
at least 90 seconds remaining. Use hypotheses already in the belief and
group the attacks by piece type and square, then measure whether
the alternatives reduce exposure to those attacks without increasing
the king-loss count across the uniform sample. Keep the existing
visible-hanging check and compare close moves only.

This is a local variant pending team review. Replay the loss cases and a
control set from wins, then run a color-swapped smoke test at the arena
clock. A larger paired match would be required to estimate strength.

## Initial results

The default variant avoided four immediate losses in ten replayed positions
and changed none of seventeen winning controls. A wider shortlist recovered
two of the five clock-eligible misses and left all controls unchanged. The
default variant won both games of one local color-swapped 180+2 pair. These
results support continuing the experiment and leave strength unmeasured.

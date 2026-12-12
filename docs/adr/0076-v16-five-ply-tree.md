# 0076. Share one second across four- and five-ply passes

- **Status:** Proposed
- **Date:** 2026-12-09
- **Step:** V16 experiment
- **Decided by:** Claude Code

## Decision

Extend ADR 0075 with a fifth ply under a shared one-second deadline for
both deepening passes. At ply five, choose a shared continuation for
worlds with the same observations after each of the two preceding plies.
Advance the comparison depth only when both root candidates return scores.
Use the existing improvement threshold and broad king-risk and visible-hang
checks for the final move.

## Evidence

**Verified:** the test suite exercises fifth-ply evaluation. **Unverified:**
middlegame completion rates and playing strength.

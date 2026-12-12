# 0081. Sample among near-tied safe opening moves

- **Status:** Proposed
- **Date:** 2026-12-09
- **Step:** V16 experiment
- **Decided by:** Claude Code

## Decision

For the first three turns of the opening-budget variant, filter alternatives
using the existing broad king-risk and visible-hang checks. Require each
alternative to be within 0.08 of V16's original move on the initial scoring
scale. Sample moves within 0.10 of the best remaining tree score using
exponential weights with a temperature of 0.05 and the agent's seeded
random number generator. Retain the deterministic decision from turn four.

## Evidence

**Verified:** a seeded regression exercises both close moves and excludes
an unsafe high scorer and a weak move. **Unverified:** playing strength
and opening diversity over a game corpus.

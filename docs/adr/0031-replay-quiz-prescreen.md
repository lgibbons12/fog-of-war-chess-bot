# 0031. Pre-screen variants with replay quizzes on real arena losses

- **Status:** Proposed
- **Date:** 2026-12-07
- **Step:** experiment tooling (Misty hybrids)
- **Decided by:** Claude Code (AJ asked for the quizzes)
- **Source:** `harness/replay_quiz.py`; project file `replay-quiz/README.md`

## Context

Local games against our own bots don't reproduce how we lose on the arena (hidden checks, queens taken by hidden pieces after Misty's board list empties). AJ wanted a check that takes minutes and targets those losses directly.

## Decision

For each lost arena game, the candidate is fed our real observations and asked for a move on each of our plies, then told the real move was played, so its beliefs follow the real game. On the last 5 of our moves, its choice is scored against the real move on the true board (harness only): king capturable, material hung after one capture with recapture, queen hung. Scores: losing moves avoided, bad earlier moves fixed (real move hung 3+), earlier moves made worse, and losses with an escape. `misty` is the control and should mostly repeat its own moves.

## Alternatives considered

- **Play a fresh game from each pre-loss position:** needs a model of the opponent's replies; rejected as slower and less faithful.

## Evidence

See `replay-quiz/README.md` and the project test log for the first runs (verified there).

## Consequences

The quiz is a pre-screen, not a strength measure: a fixed move on the spot doesn't mean the game is saved, and a variant could pass the quiz while losing more material elsewhere. Matches (with early stopping, ADR 0030) still decide.

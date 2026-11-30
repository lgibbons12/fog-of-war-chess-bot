# 0022. Score opponent models on the most recent games, not on held-out teams

- **Status:** Accepted
- **Date:** 2026-11-29
- **Step:** 4
- **Decided by:** Liam (choosing between options Claude Code presented)
- **Source:** `docs/step-4-opponent-model.md` § Part A, § Resolved questions
- **Supersedes:** the "teams held out from fitting" wording in the offline gate of [0020](0020-post-arena-plan.md) (decision item 4)

## Context

The offline gate (ADR 0020) scores an opponent model on arena moves it wasn't fit on. Some held-out set is needed, and the choice decides what the score means.

## Decision

Sort games by `createdAt` (ties broken by `id`). Fit on the oldest 80%, and score on the newest 20%. Games involving our own team are always held out.

## Alternatives considered

- **Hold out 20% of teams** (the draft spec): measures how well the model generalizes to unseen teams. Rejected: the arena teams we'll face next week are mostly the same teams, playing newer versions of their bots. Testing on the most recent games measures that directly.

## Evidence

None yet. This is a measurement choice made before any fitting.

## Consequences

- **The same teams appear on both sides of the split,** so the score will be somewhat optimistic for teams whose style is stable. A per-team breakdown of the held-out score is worth reporting.
- **Teams that changed bots recently will show up as harder-to-predict moves,** which is the realistic case.

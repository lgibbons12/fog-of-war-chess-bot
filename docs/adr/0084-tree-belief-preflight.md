# ADR 0084: Require a validated belief preflight before tree search

Date: 2026-12-09

Status: Proposed

Decided by: Claude Code

## Decision

The opponent-belief tree receives a validated `BeliefSnapshot` only after a
preflight barrier completes. The barrier drains the observation history,
updates the beam transactionally, and retries from the immutable event log at
wider beams (48, 144, then 432 worlds) when the current beam has no match.

Partial updates and empty beliefs are never committed. A timeout preserves the
last committed state and skips the tree for that move. The tree context also
validates that the baseline and at least one alternative are legal in every
world being searched. Every skip is recorded with an explicit reason.

## Rationale

The previous implementation updated the belief opportunistically at the start
of move selection and silently bypassed the tree when its cursor lagged, its
beam was empty, or the baseline was not common to all worlds. That made tree
coverage intermittent and obscured why the V16 fallback was selected. The
preflight barrier makes the invariant explicit: the tree either searches one
complete synchronized snapshot or does not start.

Fog of war still makes it impossible to guarantee that the true board remains
inside a finite beam. The architecture guarantees only that a search never
uses an empty, partial, or internally inconsistent snapshot.

## Verification

Unit tests cover wider-beam recovery, transactional timeout preservation, and
common-action validation. The focused tree/safety suite passed with the native
extension loaded, and a referee protocol smoke game completed without a
failure.

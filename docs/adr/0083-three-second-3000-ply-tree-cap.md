# ADR 0083: Cap minimax tree work at three seconds or 3000 plies

Date: 2026-12-09

Status: Proposed

## Decision

The opponent-belief minimax reranker uses one shared wall-clock deadline of
three seconds and a shared simulation budget of 3000 plies for each tree
search. The same limits apply during the opening breadth-first pass. The
screening phase and queue-based deepening therefore cannot each consume a
separate three-second allowance.

The tree stops when either limit is reached. Existing safety checks still run
after the tree and can retain V16's baseline move when a deeper candidate is
not clearly better or introduces additional risk.

## Rationale

A single deadline makes the limit predictable and prevents the shallow screen
plus deepening stages from doubling the intended time. A shared ply counter
also bounds work across all worlds, candidate roots, and continuation
branches, rather than applying an independent cap to every move.

## Verification

The tree unit tests assert the deadline and 3000-ply configuration. The
focused opponent-belief test suite and protocol smoke tests are used to verify
that the bounded search remains compatible with the referee protocol.

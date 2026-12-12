# ADR 0085: Promote the V16 opponent tree to the project default

Date: 2026-12-09

Status: Proposed

Decided by: Claude Code

## Decision

The project launchers and package script now default to
`msf_om2tg_hidden_tree`. The prior V16 agents remain registered under their
existing names so they can still be used as controls in matches and replay
studies.

## Rationale

The tree agent preserves V16's scoring and safety stack, adding the bounded
opponent-belief minimax reranker and transactional preflight. Promoting the
registry variant makes the tested implementation the bot users run by default,
while retaining explicit control names for reproducible comparisons.

This is a deployment choice, not a claim that the small color-swapped match
established a strength improvement: that match split 1–1 and diagnostics did
not show tree-driven move changes.

## Verification

Launcher tests assert that `run.sh`, `bot/run.sh`, and `scripts/package.sh`
default to the tree agent. The focused opponent-tree suite and a referee smoke
game pass with the native extension loaded.

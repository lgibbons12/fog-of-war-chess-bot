# ADR 0086: Resolve package-check interpreters by command name

Date: 2026-12-09

Status: Proposed

Decided by: Claude Code

## Decision

`scripts/check_package.sh` accepts either an interpreter path or a command name
such as `PYTHON=python3`. It resolves command names with `command -v` and
reports a clear error when the interpreter cannot be found.

## Rationale

The previous checker assumed `.venv/bin/python` and treated `python3` as a
relative path, producing errors such as `cd: .venv/bin: No such file or
directory` or `/python: No such file or directory` on otherwise valid
checkouts.

## Verification

Shell syntax validation passes, and the generated V16 tree package completes a
local `fow`/time-control handshake and prints `ready`.

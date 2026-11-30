# 0021. Allow the course runtime's preinstalled libraries in `bot/` (relaxes AGENTS.md invariant 6)

- **Status:** Accepted
- **Date:** 2026-11-29
- **Step:** 4
- **Decided by:** Liam (Claude Code raised the trade-off)
- **Source:** starter `README.md` § Runtime and resource limits; ADR 0020

## Context

Invariant 6 in `AGENTS.md` limited `bot/` to the standard library plus `chess==1.11.2`. That's our team's own rule, not the course's. The arena runtime preinstalls NumPy 2.3.5, PyTorch 2.10.0+cpu, JAX/jaxlib 0.11.2, ONNX Runtime 1.24.2 and ONNX 1.20.1, and these don't count toward the zip limits. JJ's v3 opponent model (ADR 0020) needs one of them.

## Decision

- Code under `bot/` may import the libraries the course runtime preinstalls, at those versions. Nothing else may be added without asking.
- The v2 feature model and every existing agent stay standard-library-only.

## Alternatives considered

- **Keep the invariant:** rules out v3, or forces a pure-Python network, which would be too slow per particle.
- **Allow any pip package by vendoring it:** rejected. It's unnecessary, and it risks zip-size and runtime-compatibility problems.

## Evidence

- The library list and versions are from the starter `README.md` (verified by reading).
- Whether v3 can meet the time budget on arena hardware is **unverified**. It's a v3 gate item in `docs/step-4-opponent-model.md`.

## Consequences

- `AGENTS.md` invariant 6 is updated to match.
- Local testing of any agent that uses these libraries needs the same versions installed in the dev venv.
- The arena runs Python 3.14.8, while our venvs run older versions. Agents that use the new libraries should be checked once on 3.14 before upload.

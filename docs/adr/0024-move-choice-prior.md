# 0024. Add an arena-fitted move-choice prior to our own move ranking (Step 4b)

- **Status:** Accepted (accepted by Liam 2026-12-06)
- **Date:** 2026-12-06
- **Step:** 4b
- **Decided by:** Claude Code, accepted by Liam
- **Source:** `docs/step-4b-move-prior.md`; ADR 0023; `docs/results/2026-12-05-v2-starter-gate/`

## Context

- ADR 0023 rejected the opponent-model lever: v2 predicts arena moves far better than `uniform` but didn't change play or beliefs.
- Its evidence also shows that `hunter`, a 2 ms/move bot that plays the arena-fitted model's top-scored move after the known-loss check, beats v1.
- Five days remain before the Dec 11 bot deadline. AJ owns the fitted model, and JJ has an observation-based transformer policy.

## Decision

- Amend Step 4 with **Step 4b**: v1's key gains a prior term, `(known_loss, -(material - λ·p_loss + β·s(m)), exposure, rng)`.
  - `s(m)` is a deterministic log-scale score of *our* move from a `MovePrior`.
  - The first prior is the fitted feature model on hunter's guessed board (AJ). The second is JJ's transformer policy (v3).
- **Safety, the particle tracker and its `uniform` opponent model stay as in v1.**
- β is swept over {3, 10, 30}. The chosen β must be confirmed against v1 on fresh seeds (3–5) before upload, because picking the best of several βs on one seed set inflates the result.
- Full details, tests and the gate: `docs/step-4b-move-prior.md`.

## Alternatives considered

- **Upload `hunter` itself:** it beats v1 locally, but it has no particles and no `p_loss`. It would throw away the one belief signal we have. Kept as a fallback arena probe if no prior agent passes the gate.
- **Particle coverage only** (more particles, model-aware regeneration): it targets the 41% of losses where the attacker had zero weight, and it runs in parallel (Liam with Claude Code). It isn't a substitute, because the n = 256 gain (+0.030) was over the time budget.
- **Use the prior inside the particle tracker as well:** rejected for now. It would mix two changes, and v2 showed no gain from that side.

## Evidence

- **v1 vs `hunter`:** 0.467 [0.439, 0.495], 1,200 games (verified, `docs/results/2026-12-05-v2-starter-gate/`).
- **The feature model's held-out top-1 on arena moves:** 21.0% vs 4.2% for uniform (verified, `docs/results/2026-12-05-opponent-fit/`).
- **That combining the prior with v1's ranking beats both:** unverified; the Step 4b gate tests it.

## Consequences

- It gives AJ and JJ a shared interface and gate, and lets their work start Dec 6 without waiting on each other.
- It needs a small refactor of `hunter` (moving `guessed_board` into `bot/move_prior.py`), with a test that hunter's moves don't change.
- The paper gets a clean comparison: the same fitted model used to predict the opponent (no gain) versus used to choose our moves (to be measured).

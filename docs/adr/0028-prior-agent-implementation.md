# 0028. Prior agent (Step 4b Part B) implementation choices, and a top-K reply check as the next variant

- **Status:** Proposed
- **Date:** 2026-12-06
- **Step:** 4b
- **Decided by:** Claude Code (implementation details); the top-K variant was requested by AJ
- **Source:** `docs/step-4b-move-prior.md` Part B; `bot/agents/particle_agent.py`; `tests/test_prior_agent.py`; `docs/log.md` § Step 4b, Part B

## Context

Part B adds `beta` and `prior` to `ParticleAgent`, and the spec leaves a few details open. AJ also asked for a follow-on variant that uses the arena-fitted model to anticipate the opponent's *reply*. Neither v1 nor v2 does that: in both, the opponent model only weights particle branches, decisions see particles only through `p_loss`, and `material` ignores replies.

## Decision

1. **The prior term is added to material in every keyed mode except `particle_v2`.** `material + β·s(m)` replaces `material` in the particle, unavailable, `time_guard` and `error` keys. A prior with `lam=None` raises `ValueError`, because the spec defines no `particle_v2` key with a prior.
2. **Bad prior output counts as a prior failure.** A wrong number of scores or a non-finite score is treated like an exception. Outside strict mode that means a stderr traceback, `s = 0` for the rest of the game, and `prior_off: true`.
3. **Only prior agents gain the new decision-record fields:** `prior`, `beta`, `prior_score`, `prior_off` and `prior_seconds`. v1's record is unchanged.
4. **With a prior and β = 0, the prior still runs** (observe and scores). Spec test 1 then exercises the full code path rather than a short-circuit.
5. **Next-step variant, after Part B.** It is not built yet, and it needs a spec amendment signed off by Liam. In this *top-K reply check*:
   - Rank moves the Part B way and take the top 3.
   - For each, check the opponent's 5 most likely replies (by the feature model) on about 16 sampled particles.
   - Subtract the expected material loss from those replies and re-rank. The check can only demote a move; it never promotes one from outside the top 3.
   - Gate it the same way as Part B, against the best Part B agent.

## Alternatives considered

- **Short-circuit the prior at β = 0:** simpler, but then test 1 wouldn't test the prior path at all.
- **Full one-ply expectimax over all replies and all 64 particles:** about 64 × 30 × 30 reply evaluations per decision, likely over the time budget. The top-K version bounds it to about 3 × 16 × 5.

## Evidence

- Spec tests 1, 4 and 5 pass, and the full suite passed (94) on Linux (verified, 2026-12-06, cloud container).
- That the top-K reply check helps: unverified.

## Consequences

- The paired comparisons in the β sweep can reuse v1's rows against `hunter` and `particle_ev100_capture` from `docs/results/2026-12-05-v2-starter-gate/summaries/` (assumed): the seeds (0–2) and pair count (200) match, and neither hunter (spec test 2) nor v1 (test 1) has changed.
- The top-K variant needs its own spec section before any code.

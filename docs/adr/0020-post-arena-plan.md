# 0020. After a 0–30 arena start: keep v1 live, fit the opponent model to arena replays, gate on held-out arena data

- **Status:** Accepted (the held-out set in item 4 is superseded by [0022](0022-hold-out-recent-games.md); the roles in item 6 were revised on 2026-11-29, see `docs/log.md` § Step 4)
- **Date:** 2026-11-29
- **Step:** 4
- **Decided by:** Liam, in a planning session with Claude Code (Claude Code proposed each option)
- **Source:** `docs/results/2026-11-29-arena-first-30/`; `docs/log.md` § Arena upload; `docs/step-4-opponent-model.md`

## Context

`particle_ev100` passed every local gate: 0.617 against `safety_v2` and 0.762 against `baseline` (ADR 0019). Then it lost its first 30 rated arena games (team NeuMan, v1). The local gates measured us against weak opponents, so they didn't predict arena strength.

The constraints:
- The bot is due 2026-12-11 23:59 and the report 2026-12-13 23:59.
- The grade doesn't depend on arena rating, but a better arena result makes a better paper.
- The staff allow using the public arena replays, which cover 311,304 completed games with true boards as of 2026-11-30.

## Decision

1. **Keep v1 active on the arena.** It was the first upload, so there's nothing to roll back to, and every game it plays is diagnostic data. `safety_v2` isn't uploaded as a stopgap, because nothing shows it would do better there.
2. **Diagnose before changing anything.** Rerun a particle tracker over our side's view of the arena games, and compare the estimated `p_loss` on each losing move with the outcome.
3. **Fit the opponent model to arena replays.** This is Step 4, replacing the planned Stockfish step, which is deferred.
   - **v2:** a hand-built feature model, a weighted sum of move features turned into probabilities. Its weights are fit on arena replays and stored as constants, so it needs only the standard library.
   - **v3:** JJ's transformer, trained on the same data. It ships only if it beats v2 on the offline score and stays within the time budget. It needs the dependency rule relaxed (ADR 0021).
4. **The gate before any upload has two parts:**
   - **Offline:** the opponent model's log-likelihood of the moves actually played, on arena replays from teams held out from fitting, must beat `uniform`.
   - **Gameplay:** v2 must beat v1 head to head, and must do better than v1 against harder local opponents (a feature-model "hunter" and the `capture`-model particle agent).
5. **Schedule:** diagnosis by Dec 1, v2 uploaded by Dec 7, a possible v3 by Dec 10, and no bot changes after Dec 11.
6. **Roles:**
   - Liam and Claude Code: diagnosis and v2.
   - JJ: the replay data pipeline and v3.
   - AJ: the report skeleton, from Dec 2.

## Alternatives considered

- **Upload `safety_v2` as a stopgap:** rejected. It lost to v1 locally 0.383 to 0.617, and nothing suggests the arena reverses that.
- **Go straight to JJ's model for v2:** rejected for v2 because of time and the per-particle CPU cost on arena hardware, which measured about 10× slower per move than locally. Kept as v3.
- **Gate only on gameplay against our own agents:** rejected. That's the gate that just failed to predict the arena.
- **Step 4 as planned (Stockfish):** deferred. Deeper search on top of a miscalibrated belief doesn't fix the belief.

## Evidence

- **0 W / 0 D / 30 L on the arena; the rating fell from 1500 to 1413** (verified, `docs/results/2026-11-29-arena-first-30/`).
- **No losing move was a known loss** by our own check; every loss came from exposure to hidden squares (verified).
- **Stderr was clean:** the time guard and error fallback never fired (verified).
- **A miscalibrated opponent model is the main hypothesis** (unverified). The uniform model underestimates opponents that hunt the king on purpose. Decision item 2 tests it.

## Consequences

- Step 4's spec is `docs/step-4-opponent-model.md`.
- The paper gets a measured progression: uniform → features → learned model, scored on the same held-out arena games.
- The arena rating keeps falling while v1 is live. That's accepted.

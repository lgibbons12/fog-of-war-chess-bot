# Step 4b Spec: Move-Choice Prior (amendment to Step 4)

> **Status: Approved** by Liam on 2026-12-06 (drafted by Claude Code the same day). Decision record: ADR 0024 (Accepted). It amends `docs/step-4-opponent-model.md`: everything there stays, and this adds a new decision rule plus its own gate.

**Goal.**
- Rank our own safe moves partly by **how likely a strong arena player would be to make them**, as well as by material and `p_loss`.
- Do it first with the fitted feature model (AJ), then with JJ's transformer policy (v3).

**Why** (all verified, ADR 0023):
- The v2 opponent model predicts real arena moves well, but using it to model the opponent didn't help: v2 vs v1 scored 0.504 [0.475, 0.532].
- `hunter`, which ignores particles and plays the move the feature model scores highest (after the known-loss check), beats v1: **v1 scores 0.467 [0.439, 0.495]** against it at 2 ms per move.
- So the arena-fitted model seems to carry useful information about *good moves*, which v1's material-first ranking lacks.

**Parts.**
- **A.** The `MovePrior` interface and the feature prior (Claude Code: a small refactor of existing code).
- **B.** The prior agent and β sweep (AJ).
- **C.** The transformer prior, v3 (JJ).
- **D.** Gate and upload.

**Out of scope.**
- Changes to the safety layer, the particle tracker, or the opponent model inside it (it stays `uniform`, as in v1).
- Search beyond one ply, and Stockfish.
- Re-tuning λ, unless the Part D results show a need.

## Facts this relies on

- **v1's key** (verified, `bot/agents/particle_agent.py`): `(known_loss, -(material - λ·p_loss), exposure, rng)` with λ = 100.
  - `material` is in units of 10 × piece value (a pawn is 10).
  - In `time_guard` and `error` modes the key is `(known_loss, -material, exposure)` + rng.
- **The feature score** (verified, `bot/opponent_model.py`): `s(m) = V2_WEIGHTS · features(board, m)` is a log-probability up to a constant, in nats.
  - Typical values: castling +2.9, capture of a pawn about +1.9, moving onto an attacked square −1.0.
  - `features` takes a full `FowBoard` with the side to move set. It was fit with the mover's own pieces as "our" side, so it applies to our moves the same way it applied to arena players' moves.
- **`hunter` already builds a full board from one observation** (verified, `bot/agents/hunter_agent.py` `guessed_board`): visible pieces as observed, hidden squares empty, and the enemy king on its last-seen square.

## Part A: `MovePrior` interface and the feature prior (`bot/move_prior.py`, stdlib only)

- **Interface:**
  - `prior.observe(obs: str) -> None` is called on every observation, in order, including several between our moves.
  - `prior.scores(rights, moves: list[chess.Move]) -> list[float]` returns one finite log-scale score per move, in the given order. Only differences between scores matter. `rights` is the tracker's castling-rights bitmask.
  - A prior sees only observation strings and castling rights (invariant 1). It must be deterministic: no randomness at all.
- **`FeaturePrior(weights=V2_WEIGHTS)`:** move `guessed_board` and the enemy-king memory out of `HunterAgent` into this class. `scores` returns `V2_WEIGHTS · features(guessed_board, m)`.
  - `HunterAgent` then uses `FeaturePrior`. **Its moves must not change** (test 2).
- **Registry:** `PRIORS = {"features": FeaturePrior}`. JJ's prior is added in Part C.

## Part B: The prior agent (`ParticleAgent`, owner AJ)

- **New keyword `beta`, and `prior` (a `PRIORS` name), on `ParticleAgent`.** The key becomes:
  - particle modes: `(known_loss, -(material - λ·p_loss + β·s(m)), exposure, rng)`;
  - `time_guard` / `error` modes: `(known_loss, -(material + β·s(m)), exposure, rng)`. The prior is cheap, so it stays on.
  - `beta = 0` or `prior=None` gives **exactly** v1 (test 1).
- **If the prior raises:** outside strict mode, print the traceback to stderr, set `s(m) = 0` for the rest of the game, and record `prior_off` in `last_decision`. In strict mode the exception propagates.
- **The RNG invariant is unchanged:** exactly one `self.rng.random()` per legal move, in tracker order. The prior draws no randomness.
- **Record in `last_decision`:** the chosen move's `s(m)`, and `prior_seconds` (time spent in `observe` + `scores` since the last decision).
- **Agents to register:** `particle_ev100_prior{3,10,30}`, meaning λ = 100, prior `features`, and β = 3, 10, 30.
  - The scale: at β = 10, one nat is worth one pawn, so castling is worth about 3 pawns. At β = 30 the prior dominates material, close to `hunter` plus safety and `p_loss`.
  - If the best β is at an end of the grid, extend it by one step (1 or 100), as was done for λ in Step 3.
- **AJ's opening idea (optional, after the sweep):** separate weights for the opening (for example, plies 0–19) fit with `harness/fit_opponent_model.py` on opening positions only. Register it as a second prior. It's judged by the same gate, and recorded in an ADR if it helps.

## Part C: Transformer prior, v3 (owner JJ)

- **`TransformerPrior`** implements the same interface: it keeps its own observation history from `observe`, and `scores` returns log policy probabilities over `moves`.
- **Training:** arena replays, with the time-based split of ADR 0022: fit on the oldest 80% (`harness/arena_data.split_by_time`), and report held-out top-1 and nll on our moves' side against `FeaturePrior` used as a policy.
  - Imitating only the stronger players is allowed (for example, the top half of the leaderboard). If you do that, record the filter in an ADR.
- **Runtime:** PyTorch CPU or ONNX Runtime (ADR 0021).
  - Weights ship inside `bot/`, so `scripts/package.sh` must include them. Check the zip's size before relying on it.
  - The model must load within the 15 s `ready` limit.
  - Set the thread count to at most 2: the arena gives us 2 cores.
- **Agent:** `particle_ev100_tprior<β>`, with the same β handling as Part B. Its β grid is chosen by JJ, since its scores are on a different scale from the feature prior's.

## Part D: Gate and upload

A prior agent is uploaded only if **all** of these hold, over 200 pairs × seeds 0–2 unless stated:

1. **Head to head:** it beats v1 (`particle_ev100`) with a pooled 95% lower bound above 0.5.
2. **Confirmation on fresh seeds:** the one β (or prior) picked in item 1 is rerun head to head against v1 on **seeds 3–5**, and its lower bound is still above 0.5. Choosing the best of several βs on the same seeds inflates the result; this guards against that.
3. **Harder opponents:** its paired difference against v1 is not significantly negative against either `hunter` or `particle_ev100_capture`, meaning the CI's upper bound is above 0. Report both, with CIs.
4. **Safety and time:**
   - no `error` or `prior_off` decisions;
   - locally, the maximum per-move time is at most 1.5× v1's (Step 4 Part D);
   - for v3, the 15 s load limit holds and the median per-move time × 10 (the arena slowdown) stays under 2 s;
   - the full test suite passes on Linux, and `scripts/check_package.sh` passes.

**v3** is gated against the best uploaded or gated feature-prior agent in place of v1, if one exists.

**Calendar:** the first candidate is gated by **Dec 8** and uploaded that evening if it passes. The final upload is by **Dec 10**.

## Tests

1. **β = 0 is v1:** `particle_ev100` and the prior agent with β = 0 make identical moves and identical RNG calls over 20 harness games (both colors, fixed seeds).
2. **`hunter` is unchanged** by the refactor: the same moves over 20 harness games against `particle_ev100`, compared with saved move lists from before the refactor.
3. **`FeaturePrior.scores`:**
   - the scores are finite, one per move, for every decision in 50 harness games;
   - a fixture position where castling is legal gives castling the highest score, matching the model's largest weight.
4. **Prior failure:** a prior that raises gives `prior_off` and v1's moves outside strict mode, and raises in strict mode.
5. **The registered prior agents** pass the existing protocol and determinism tests.

## Report back

- The β sweep table: head to head vs v1, and vs `hunter` and `particle_ev100_capture`, with CIs and timing.
- The confirmation run on seeds 3–5.
- For v3: held-out policy scores, load time, per-move time, and the gate table.
- The arena record after upload.

## Resolved questions (Liam, 2026-12-06, approved as proposed)

1. **Should the prior also shape the opponent model in the particle tracker?** Proposed: no. It's kept `uniform` so the result isolates one change, and v2 showed no gain from that side.
2. **Is β chosen per prior by its owner, within this gate?** Proposed: yes, so AJ and JJ don't wait on each other.

# Architecture Decision Records

This folder records the significant decisions made on this project: what we chose, what we rejected, and the evidence. Each record is written so it can be lifted into the final paper with little editing: the "Context" section becomes motivation, "Alternatives" becomes the ablation discussion, and "Evidence" carries the numbers.

`docs/log.md` stays the chronological lab notebook. ADRs are the curated layer on top of it: one decision per file, and each one cites the log section it came from.

## When to write one

Write an ADR when a choice meets **any** of these:

- It changes what the submitted bot does (agent ordering, arena agent, tracker semantics).
- It resolves a spec ambiguity or conflict, or deviates from a spec.
- It changes how we measure things (seeding, gates, statistics, harness behavior).
- A reasonable teammate or reviewer could have chosen differently and would want to know why.

Don't write one for routine implementation details that a spec already dictates.

**Agents (Claude Code and others):** whenever you make or propose a decision like the above, add an ADR in the same change. Set `Decided by` honestly. If you made the call yourself while implementing, write `Claude Code`, and set the status to `Proposed` until a human reviews it.

## Format

File name: `NNNN-short-kebab-title.md`, numbered in order and never reused. Copy `template.md`.

**Status values:**
- `Proposed`: written, not yet reviewed by the team.
- `Accepted`: reviewed and in effect.
- `Rejected`: considered and not adopted. Keep the file, since negative results belong in the paper.
- `Superseded by NNNN`: replaced by a later ADR. Never edit an accepted ADR's decision; write a new one.

**Evidence labels** follow `AGENTS.md`: **verified** (we ran it), **assumed** (inferred from reading code), and **unverified** (a hypothesis).

## Index

| # | Title | Status | Step | Decided by |
|---|---|---|---|---|
| [0001](0001-stepwise-spec-driven-workflow.md) | Step-wise, spec-driven development with human review | Accepted | — | Team |
| [0002](0002-reuse-referee-rules.md) | Reuse the referee's rule functions; never reimplement rules | Accepted | 0 | Team |
| [0003](0003-in-process-harness-equivalence.md) | In-process harness, held to the referee by a frame-by-frame equivalence test | Accepted | 0 | Team (spec) |
| [0004](0004-submission-zip-layout.md) | Submission zip keeps `bot/` as a package | Accepted | 0 | Claude Code, agreed by team |
| [0005](0005-tracker-test-without-editing-starters.md) | Test the copied tracker by source identity instead of editing starter tests | Accepted | 0 | Claude Code |
| [0006](0006-pair-seeding.md) | Seed match pairs from `"{base_seed}:{i}"` | Accepted | 1 | Claude Code |
| [0007](0007-strict-vs-arena-failure-modes.md) | Strict mode in the harness, fail-soft in the arena | Accepted | 1–2 | Spec + Claude Code |
| [0008](0008-possibility-for-safety.md) | Worst-case possibility decides king safety; probability ranks safe moves | Accepted | 1 | Team |
| [0009](0009-material-before-exposure.md) | Rank material before exposure; ship `safety_v2` | Accepted | 1–2 | Spec gate, Claude Code evidence |
| [0010](0010-factored-possibility-tracker.md) | Factored per-piece possibility tracker with independent expansion | Accepted | 2 | Team (spec) |
| [0011](0011-rays-through-hidden-squares.md) | Rays continue only through harmless hidden squares | Accepted | 2 | Claude Code |
| [0012](0012-known-attackers-need-clear-lines.md) | A visible attacker is "known" only along a fully visible line | Accepted | 2 | Claude Code |
| [0013](0013-keep-safety-v2-over-tracked-v2.md) | Keep `safety_v2` as the arena agent; don't ship `tracked_v2` | Accepted | 2 | Spec gate |
| [0014](0014-particle-filter-design.md) | Step 3 particle filter: enumerated children, referee-only consistency, risk as expected value | Accepted | 3 | Claude Code, accepted by Liam |
| [0015](0015-resample-only-above-n.md) | Resample only when distinct boards exceed `n` | Accepted | 3 | Claude Code, accepted by Liam |
| [0016](0016-particle-tracker-configuration.md) | Particle tracker configuration: n = 256, uniform, resample above n, re-expand on depletion | Accepted | 3 | Claude Code, accepted by Liam |
| [0017](0017-particle-agent-fallbacks.md) | Particle agent fallbacks: the time guard and errors switch particles off for the game; depletion substitutes exposure | Accepted | 3 | Claude Code, accepted by Liam |
| [0018](0018-particle-count-64.md) | Particle agents use n = 64, the largest count that meets the per-move budget (supersedes 0016's n) | Accepted | 3 | Liam |
| [0019](0019-ship-particle-ev100.md) | Ship `particle_ev100` as the arena agent; keep the uniform opponent model | Accepted | 3 | Claude Code, accepted by Liam |
| [0020](0020-post-arena-plan.md) | After a 0–30 arena start: keep v1 live, fit the opponent model to arena replays, gate on held-out arena data | Accepted | 4 | Liam |
| [0021](0021-allow-course-runtime-libraries.md) | Allow the course runtime's preinstalled libraries in `bot/` (relaxes invariant 6) | Accepted | 4 | Liam |
| [0022](0022-hold-out-recent-games.md) | Score opponent models on the most recent games, not on held-out teams | Accepted | 4 | Liam |
| [0023](0023-v2-feature-model-not-shipped.md) | Don't upload the v2 feature opponent model: it fails the gate and doesn't improve arena beliefs | Accepted | 4 | Claude Code, accepted by Liam |
| [0024](0024-move-choice-prior.md) | Add an arena-fitted move-choice prior to our own move ranking (Step 4b) | Accepted | 4b | Claude Code, accepted by Liam |
| [0025](0025-misty-core-experiment.md) | Run Misty as an independent arena candidate | Proposed | Misty experiment | Codex |
| [0026](0026-misty-coverage-depth.md) | Tune Misty belief coverage and tactical depth separately | Proposed | Misty experiment | Codex |
| [0027](0027-misty-phase-clock.md) | Phase-aware Misty clock (opt-in `misty_clock`) | Accepted (opt-in candidate) | Misty experiment | Codex |
| [0028](0028-prior-agent-implementation.md) | Prior agent implementation details; top-K reply check as the next variant (was a second 0025) | Proposed | 4b | Claude Code (variant requested by AJ) |
| [0029](0029-history-constrained-rebuild.md) | Rebuild collapsed particles from history-weighted supports, not by rewinding further | Proposed | Hybrid | Claude Code |
| [0030](0030-sequential-early-stopping.md) | Stop head-to-head matches early with an SPRT on pair scores (0.50 vs 0.60) | Proposed | tooling | Claude Code (asked for by AJ) |
| [0031](0031-replay-quiz-prescreen.md) | Pre-screen variants with replay quizzes on real arena losses | Proposed | tooling | Claude Code (asked for by AJ) |
| [0032](0032-deeper-hybrid-search.md) | Replace Misty's PCFR+ search in the hybrid with a two-core alpha-beta search over guessed boards | Proposed | Hybrid | Claude Code (approach approved by AJ) |
| [0033](0033-b10-n128-not-adopted.md) | Don't raise the β = 10 agent to 128 particles on its own | Accepted (shelved by AJ) | 4b | Claude Code (experiment requested by AJ) |
| [0034](0034-learned-rebuild-placement.md) | Draw full particle rebuilds from arena-learned placement weights (on in `hybrid_all`) | Proposed | Hybrid | Claude Code (idea requested by AJ) |
| [0035](0035-danger-scout-particles.md) | Danger scout particles (was a second 0026) | Rejected (shelved by AJ) | 4 | Claude Code (idea by AJ) |
| [0036](0036-hybrid-line-and-v7.md) | Hybrid Misty line: filter alone not adopted; refill baseline; ship `hybrid_all` as arena v7 | Proposed | Hybrid | AJ (uploads), Claude Code (write-up) |
| [0037](0037-hidden-danger-fixes-and-v8-pick.md) | Fix two hidden-danger bugs (random moves after an error, double-counted piece types); `hybrid_all_deep_book` leads the v8 candidates | Proposed | Hybrid | Claude Code (asked for by AJ) |
| [0038](0038-oracle-attacker-and-deep-candidate.md) | Oracle attacker opponent and "loses next turn" quiz score; propose `hybrid_all_deep` (Liam's; was 0037 on `lgibbons/local-testing`) | Proposed | Hybrid | Claude Code (Liam's session) |
| [0039](0039-outside-code-and-engine-binaries.md) | Allow outside code: vendor Misty (GPL-3), bundle Stockfish 19 | Accepted | Track B | AJ |
| [0040](0040-stockfish-belief-scoring.md) | Score v7's candidate moves with Stockfish on sampled boards (`sf_all`, `sf_top8`) | Proposed | Track B | Claude Code (asked for by AJ) |
| [0041](0041-stockfish-leaf-values.md) | Stockfish leaf values inside v7's search (`hybrid_all_sf`) | Proposed | Track B | Claude Code |
| [0042](0042-upstream-misty-obscuro-agent.md) | Upstream Misty (Obscuro rebuild) as agent `obscuro` | Proposed | Track B | Claude Code (asked for by AJ) |
| [0043](0043-v7-arena-review-fixes.md) | v7 arena review: hidden-check override, king-capturable below lost, remember last-seen pieces, spend the clock, no repetition when winning | Proposed | Arena review | Claude Code (asked for by AJ) |
| [0044](0044-pivot-to-engine-backed-bots.md) | Move from tuning v7 to engine-backed bots, several tracks in parallel | Accepted | post-4b | AJ |
| [0045](0045-testing-methods-round-robin-oracle-quiz.md) | Judge candidates by cross round-robin, oracle attacker and arena-loss quiz, not vs v7 | Proposed | Method | AJ (ask), Claude Code |
| [0046](0046-upload-sf-all-arena-v9.md) | Upload `sf_all` as arena v9 instead of `deep_book` (went 3-0-3) | Accepted | Arena | AJ |
| [0047](0047-upload-misty-sf-arena-v10.md) | Upload `misty_sf` as arena v10 (5-1-0 in its first 6) | Accepted | Arena | AJ |
| [0048](0048-drop-v7-belief-line.md) | Drop bots built on v7's particle belief (`v8_sf`, `v8_sf_book`, `sf_all`, `sf_top8`, `deep_book`, `hybrid_all_sf`) | Proposed | Selection | Claude Code |
| [0049](0049-obscuro-rust-port-two-cores.md) | Port Obscuro's hot Python paths to Rust, two Stockfish engines on two cores | Proposed (in progress) | Track B | AJ (ask), Claude Code |
| [0050](0050-misty-sf-exact-belief-stockfish.md) | `misty_sf`: Misty's exact Rust belief + Stockfish scoring; mate fix; `msf_*` ablation | Proposed | Track B | Claude Code (asked for by AJ) |
| 0051, 0052 | Reserved for the misty_sf thread | – | – | – |
| [0053](0053-round-robin-standings-dec8.md) | Round-robin standings Dec 8 05:45 UTC: keep clock, king-first, deep, mate fix; drop v2/v3/v4, heavy, repair | Proposed | Selection | Claude Code |

Numbering note (Dec 7): PR 3 (Misty) uses 0025 to 0027, so our second 0025 became 0028, the unnumbered history-rebuild draft 0029, and the side-branch drafts for 128 particles, the learned rebuild and danger scouts 0033 to 0035.

Numbering note (Dec 8, branch `adr-dec8`): ADRs were numbered on separate branches and collided. Canonical numbers from here on:
- 0037 is the hidden-danger fixes / v8 pick. Liam's oracle-attacker ADR (0037 on `lgibbons/local-testing`) is **0038**; delete the old `0037-oracle-attacker-and-deep-candidate.md` when that branch merges.
- 0042 is upstream Misty / `obscuro`. `roundrobin-dec7` (local) renumbered the hidden-danger ADR as `0042-hidden-danger-fixes-and-v8-pick.md`, which duplicates 0037; `misty-sf-dec8` carries a stale `0037-upstream-misty-obscuro-agent.md` that duplicates 0042. Delete both copies on merge.
- On `sf-leaf-dec7`, `0025-prior-agent-implementation.md` is 0028 and `00XX-history-constrained-rebuild.md` is 0029.
- 0051 and 0052 are reserved for the misty_sf thread. Next free number: 0054.
- `docs/decision-log.md` lists every decision with its results folder; `docs/bots/README.md` has one record per bot.

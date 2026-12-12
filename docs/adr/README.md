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
| [0042](0042-upstream-misty-obscuro-agent.md) | Run upstream Misty (Obscuro reimplementation) as `obscuro`, Rust core + bundled Stockfish 19 | Proposed | Obscuro | Claude Code (asked for by AJ) |

Numbering note (Dec 7): PR 3 (Misty) uses 0025 to 0027, so our second 0025 became 0028, the unnumbered history-rebuild draft 0029, and the side-branch drafts for 128 particles, the learned rebuild and danger scouts 0033 to 0035.
| [0040](0040-stockfish-belief-scoring.md) | Score v7's candidate moves with Stockfish on sampled particle boards (sf_all) | Proposed | Track B | Claude Code (asked for by AJ) |
| [0050](0050-misty-sf-exact-belief-stockfish.md) | `misty_sf`: Misty's exact Rust belief + Stockfish scoring on sampled boards + book + known-board search; `msf_*` ablation (keep mate fix, king-first, clock, deep; drop heavy, repair) | Proposed | Obscuro / Track B | Claude Code (asked for by AJ) |
| [0055](0055-msf-cd-book-king-check.md) | `msf_cd_book`: opening-book moves must keep the king safe on up to 2000 belief boards, not 32 | Proposed | Misty line | Claude Code (asked for by AJ) |
| [0056](0056-msf-cd-overnight-variants.md) | Four one-change `msf_cd` variants from the v11 arena losses: deepen (spend spare time), fog (hidden-check penalty), cap1m (1M belief cap), hedge (one-move-off boards after the cap) | Proposed | Misty line | Claude Code (overnight run asked for by AJ) |
| [0057](0057-msf-no-engine-fixes-and-msf-cd-bc.md) | No-engine fixes for every msf agent (engine restart, capture-aware fallback) after v11 lost pv4hte4u without Stockfish; morning candidate `msf_cd_bc` = msf_cd + book check + 1M cap | Proposed | Misty line | Claude Code (overnight run asked for by AJ) |
| [0058](0058-learned-opponent-position-model.md) | Learned opponent-position model: two stages; stage 1 = linear scorer over all of Misty's list (Rust) + net picks the 96 for Stockfish; linear trained first on 1700+ replays | Proposed | Misty line | AJ (architecture), Claude Code (write-up) |
| [0059](0059-opp-model-data-pass-crash-recovery.md) | Opponent-model data pass: crash-skipping gen.py workers, 8 GB per worker, quota refresh; pass 1 lost half its data | Proposed | Step 4 (ADR 0058) | Claude Code |
| [0061](0061-msf-om1-refit-1182-games.md) | msf_om1 refit on 1,182 games: better survival at every list size; deployed for testing; trainer streams the wide-sample eval | Proposed | Step 4 (ADR 0058) | AJ (swap and test now), Claude Code |
| [0062](0062-soft-king-veto-model-king-check-msf-om2.md) | King-safety veto made soft (the hard veto chose Rb2/Bf5 into visible pawns); king checks also on the model's top 2,000 boards; `msf_om2` proposed as v13 (8-0 sanity vs v12) | Proposed | Step 4 (ADR 0058) | AJ (priorities), Claude Code |
| [0063](0063-castling-rule-and-visible-aware-king-veto-msf-om4.md) | Castling scored under the arena rule (belief boards refused castling into check, so v10-v13 castled into hidden attackers); hard king veto back, minus moves into visible attackers; `msf_om4` proposed as v14 | Proposed | Step 4 (ADR 0058) | Claude Code (AJ away, full permissions) |
| [0065](0065-upload-msf-om2c-arena-v14.md) | Upload `msf_om2c` (v13 + arena castling rule on belief boards) as arena v14 | Accepted | Step 4 (ADR 0058) | AJ (upload), Claude Code |
| [0066](0066-model-ranked-belief-trim.md) | Trim the belief at the 1M cap by opponent-model rank plus a random slice (60/40, 80/20, 100/0 tested), not uniformly; v13 lost the true board at the cap in 4 of 8 losses | Proposed | Step 4 (ADR 0058) | AJ (idea, splits), Claude Code |
| [0067](0067-arena-loss-patterns-v11-to-v14.md) | Rank the next fixes by where arena games are lost (v11-v14 arena review) | Accepted | Misty line / opp model | Claude Code (asked for by AJ) |
| [0068](0068-low-clock-guard-for-belief-updates.md) | Low-clock guard: no model trim under 90 s left, belief cut to 200k before updates under 60 s (v15 lost tn0r416f on time) | Proposed | Step 4 (ADR 0058) | Claude Code |
| [0069](0069-rust-king-check-and-trim.md) | King-safety check and belief trim moved into Rust: same decisions, ~2.5 s per big move and ~1.5 s per trim saved | Proposed | Step 4 (ADR 0058) | AJ (approved ports), Claude Code |
| [0072](0072-v16-unchanged-view-safety.md) | Target hidden rook and queen attacks after unchanged views | Proposed | Step 4 | Claude Code |
| [0073](0073-fog-endgame-search.md) | Four-ply search in sparse endings with shared observation-based replies | Proposed | Step 4 | Claude Code |
| [0074](0074-v16-opponent-belief-tree.md) | Predict replies from a weighted posterior conditioned on the opponent's private history | Proposed | V16 experiment | Claude Code |
| [0075](0075-v16-four-ply-tree.md) | Deepen the baseline and strongest challenger to four plies under an extra 650 ms cap | Proposed | V16 experiment | Claude Code |
| [0076](0076-v16-five-ply-tree.md) | Share one second across four- and five-ply passes | Proposed | V16 experiment | Claude Code |
| [0077](0077-v16-wider-four-ply-tree.md) | Spend the one-second deepening budget on more four-ply roots and continuations | Proposed | V16 experiment | Claude Code |
| [0078](0078-v16-adaptive-ply-budget.md) | Screen legal roots at two plies and share a 1,000-ply cap across deeper comparisons | Proposed | V16 experiment | Claude Code |
| [0079](0079-v16-priority-stockfish-tree.md) | Prioritize likely moves in a deepening queue and use Stockfish leaf values | Proposed | V16 experiment | Claude Code |
| [0080](0080-v16-opening-budget.md) | Search opening roots broadly and raise the later analysis budget | Proposed | V16 experiment | Claude Code |
| [0081](0081-v16-opening-variety.md) | Sample among near-tied safe opening moves | Proposed | V16 experiment | Claude Code |
| [0082](0082-material-minimax-tree.md) | Use material-only information-set minimax in the V16 tree | Proposed | V16 experiment | Claude Code |
| [0088](0088-v16-unique-board-beam-retention.md) | Unique-board beam retention for the expanded tree prior | Proposed | V16 experiment | Claude Code |
| [0083](0083-three-second-3000-ply-tree-cap.md) | Cap minimax tree work at one shared three-second deadline or 3000 plies | Proposed | V16 experiment | Claude Code |
| [0084](0084-tree-belief-preflight.md) | Require a validated transactional belief preflight before tree search | Proposed | V16 experiment | Claude Code |
| [0085](0085-promote-tree-agent-default.md) | Promote the V16 opponent-tree agent to the project launcher and package default | Proposed | V16 deployment | Claude Code |
| [0086](0086-check-package-python-resolution.md) | Resolve package-check interpreters by command name | Proposed | Packaging | Claude Code |
| [0087](0087-observation-conditioned-tree-prior.md) | Evaluate an observation-conditioned opponent tree prior | Proposed | V16 experiment | Claude Code |

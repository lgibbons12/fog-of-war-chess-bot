# Experiment results

Saved outputs of experiment runs, kept for the final writeup. One folder per run: `YYYY-MM-DD-<short-name>/`.

Each folder contains:
- **`README.md`**: what was run and why, the exact command, the machine, the findings, and links to the ADRs or log sections that use it. Label each claim verified, assumed, or unverified.
- **Raw outputs** from the run (`*_raw.jsonl`, `*_summary.csv`, ...), so the tables can be regenerated.
- **`tables.md`** (optional): generated tables, e.g. from `python -m harness.matrix_report <folder>`.

Replays and large binaries do not go here (`replays/` is gitignored). Keep each folder small enough to commit, aiming for a few MB at most.

## Index

| Folder | Step | What |
|---|---|---|
| [2026-11-17-step3-tracker-matrix](2026-11-17-step3-tracker-matrix/README.md) | 3 | Particle-tracker decision matrix: n × opponent model × resampling trigger × recovery × diversity, scored on 60 replayed games |
| [2026-11-22-step3-timing](2026-11-22-step3-timing/README.md) | 3 | Particle agent per-move time vs n (20 games per n against safety_v2, single worker) |
| [2026-11-22-step3-gate](2026-11-22-step3-gate/README.md) | 3 | Part B gate: particle agents (λ ∈ {30, 100, 300, 1000} and the tie-break variant) vs safety_v2, 1,200 games each |
| [2026-11-27-step3-ablations](2026-11-27-step3-ablations/README.md) | 3 | `particle_ev100` ablations (capture model, n ∈ {32, 128, 256}), vs baseline and random, capture-vs-uniform head to head, particle metrics (calibration, truth coverage, log loss) |
| [2026-11-29-arena-first-30](2026-11-29-arena-first-30/README.md) | 3 | First 30 rated arena games of `particle_ev100` (NeuMan v1): 0–30, stderr logs, per-move arena timing |
| [2026-12-05-opponent-fit](2026-12-05-opponent-fit/README.md) | 4 | Starter fit of the v2 feature opponent model on arena replays; held-out nll vs uniform and capture |
| [2026-12-05-v2-starter-gate](2026-12-05-v2-starter-gate/README.md) | 4 | Part F gate of v2 (starter weights): head to head vs v1, v1/v2 vs hunter and capture agent, exploratory λ = 300/1000 |
| [2026-12-05-arena-belief-check](2026-12-05-arena-belief-check/README.md) | 4 | v1 vs v2 particle beliefs rerun on all 712 NeuMan arena games: calibration and attacker coverage |
| [2026-12-06-misty](2026-12-06-misty/README.md) | Misty experiment | Clock and scouting comparisons, public replay coverage, and referee package checks |
| [2026-12-06-misty-tuning](2026-12-06-misty-tuning/README.md) | Misty experiment | Equal-clock belief and depth comparisons, paired matches, and separate candidate ZIP checks |
| [2026-12-06-arena-field](2026-12-06-arena-field/README.md) | Misty evaluation | 822 official NeuMan games, paired local matches and 336 decisions from three arena matchups |
| [2026-12-06-misty-defense](2026-12-06-misty-defense/README.md) | Misty evaluation | Two hidden-attacker filters on frozen choices and 12 additional arena games |
| [2026-12-06-misty-middlegame](2026-12-06-misty-middlegame/README.md) | Misty evaluation | Middlegame scouting results |
| [2026-12-07-arena-loss-analysis](2026-12-07-arena-loss-analysis/README.md) | Misty evaluation | Every NeuMan v3 (Misty) arena loss: 34 of 39 decided after the board list emptied |
| [2026-12-07-hybrid-design](2026-12-07-hybrid-design/README.md) | Hybrid | Misty + particle tracker: guard, pre-filter, top-3 rerank, board refill (`hybrid_rerank_refill`, arena v6) |
| [2026-12-07-misty-fixes](2026-12-07-misty-fixes/README.md) | Hybrid | Arena-loss fixes as switches (`fix_*`), without and with the refill |
| [2026-12-07-extra-caution](2026-12-07-extra-caution/README.md) | Hybrid | `hrr_extra_safe` (caution after a rebuild, heavy guard 10%, thin trigger) vs `hybrid_rerank_refill` |
| [2026-12-07-rebuild-prior](2026-12-07-rebuild-prior/README.md) | Hybrid | Learned piece-placement table for particle rebuilds (`hybrid_rerank_refill_rp`, `bot/data/rebuild_prior.json`) |
| [2026-12-07-rebuild-study](2026-12-07-rebuild-study/README.md) | Hybrid | History-weighted rebuild and proactive top-up of thin particle sets (`hrr_history`, `hrr_topup`) on arena replays |
| [2026-12-07-replay-quiz](2026-12-07-replay-quiz/README.md) | Tooling | Replay quiz on real arena losses and SPRT early stopping (ADRs 0030, 0031) |
| [2026-12-07-deeper-search](2026-12-07-deeper-search/README.md) | Hybrid | Alpha-beta search over guessed boards on two cores (`hybrid_deep`, `hybrid_all_deep`): ~13x positions/s, depth 4+ (ADR 0032) |
| [2026-12-07-consolidation](2026-12-07-consolidation/README.md) | Summary | Plain-language overview of the bot line through arena v7 (`hybrid_all`), for the report (ADR 0036) |
| [2026-12-08-obscuro-vs-v7](2026-12-08-obscuro-vs-v7/README.md) | Obscuro | Upstream Misty (`obscuro`) vs v7 `hybrid_all`: 16.5/17 in the first games (partial), timing outliers (ADR 0037) |
| [2026-12-07-stockfish-belief](2026-12-07-stockfish-belief/README.md) | Stockfish | sf_all / sf_top8: Stockfish scores v7's candidates on sampled particle boards (ADR 0040) |
| [2026-12-08-misty-sf](2026-12-08-misty-sf/README.md) | Obscuro / Track B | `misty_sf` and the `msf_*` ablation: interim round-robin (176 games), sources for the mate-fix and arena numbers (ADR 0050) |
| [2026-12-08-obscuro-vs-v7](2026-12-08-obscuro-vs-v7/README.md) | Obscuro | Upstream Misty (`obscuro`) vs v7 `hybrid_all`: 16.5/17 in the first games (partial), timing outliers (ADR 0042) |
| [2026-12-08-misty-mixed](2026-12-08-misty-mixed/README.md) | Misty evaluation | Subprocess comparison with the repository mixed-bot and weighted-belief regression review |
| [2026-12-08-hybrid-v13](2026-12-08-hybrid-v13/README.md) | Hybrid evaluation | Isolated `hybrid_all_deep` source review and color-swapped smoke match |
- [2026-12-08-msf-cd-book](2026-12-08-msf-cd-book/README.md): book king check replays + quick match vs msf_cd (ADR 0055)
- [2026-12-08-overnight-variants](2026-12-08-overnight-variants/README.md): v11 loss review, strong-team quiz, msf_cd variants, Azure wave 1 (ADRs 0056, 0057)
- [2026-12-08-opp-model-stage1](2026-12-08-opp-model-stage1/README.md): learned opponent-position model stage 1 (linear, Rust full-list scan), quiz and match vs msf_cd_bc (ADR 0058)
- [2026-12-08-opp-model-data](2026-12-08-opp-model-data/README.md): Azure replay-data passes for the opponent model, crash recovery (ADR 0059)
- [2026-12-08-opp-model-trial1182](2026-12-08-opp-model-trial1182/README.md): trial refit on 1,182 games vs the 422-side model, survival by list size, preliminary board mixes (ADR 0061)
- [2026-12-08-opp-model-interim2687](2026-12-08-opp-model-interim2687/README.md): interim retrain on 2,687 games vs the trial and 422 models; deployed (ADR 0061 addendum)
- [2026-12-08-opp-model-boardselect](2026-12-08-opp-model-boardselect/README.md): quiz items: rebuilt 111-item strong-team quiz, items from our v11/v12 arena losses (ADR 0061)
- [2026-12-09-v16-hidden-safety](2026-12-09-v16-hidden-safety/README.md). v16 unchanged-view safety replays and local comparison (ADR 0072)
- [2026-12-09-v16-endgame](2026-12-09-v16-endgame/README.md). Fog-aware endgame search, fit and held-out comparison (ADR 0073)
- [2026-12-09-v16-opponent-tree](2026-12-09-v16-opponent-tree/README.md). Reply logging verification and color-swapped head-to-head against V16's unchanged-view safety agent (ADR 0074)
- [2026-12-09-v16-four-ply](2026-12-09-v16-four-ply/README.md). Opening timings for the four-ply comparison (ADR 0075)
- [2026-12-09-v16-five-ply](2026-12-09-v16-five-ply/README.md). Opening timing for shared four- and five-ply deepening (ADR 0076)
- [2026-12-09-v16-five-vs-four](2026-12-09-v16-five-vs-four/README.md). Color-swapped head-to-head for the five- and four-ply configurations (ADR 0076)
- [2026-12-09-v16-adaptive-plies](2026-12-09-v16-adaptive-plies/README.md). Referee smoke test for two-ply coverage and the shared 1,000-ply cap (ADR 0078)
- [2026-12-09-v16-priority-stockfish](2026-12-09-v16-priority-stockfish/README.md). Local referee smoke test for queued search with Stockfish leaves (ADR 0079)
- [2026-12-09-v16-opening-budget](2026-12-09-v16-opening-budget/README.md). Color-swapped analysis-budget variant against the prior V16 bot (ADR 0080)
- [2026-12-09-v16-opening-loss-review](2026-12-09-v16-opening-loss-review/README.md). Tactical and belief audit of the two opening-budget losses
- [2026-12-09-v16-preflight-match](2026-12-09-v16-preflight-match/README.md). Simultaneous color-swapped full games after transactional tree preflight
- [2026-12-10-tree-priors](2026-12-10-tree-priors/README.md). Fixed-width replay comparison and chronological holdout for an observation-conditioned opponent policy (ADR 0087).
- [2026-12-10-tree-prior-expanded](2026-12-10-tree-prior-expanded/README.md). Larger chronological training sample for the observation-conditioned tree prior.
- [2026-12-10-true-state-ranking](2026-12-10-true-state-ranking/README.md). Fixed-width true-board ranking methods and held-out validation for unique-board and board-mass beam pruning.

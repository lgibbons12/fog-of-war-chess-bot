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
| [2026-12-07-arena-loss-analysis](2026-12-07-arena-loss-analysis/README.md) | Misty evaluation | Every NeuMan v3 (Misty) arena loss: 34 of 39 decided after the board list emptied |
| [2026-12-07-hybrid-design](2026-12-07-hybrid-design/README.md) | Hybrid | Misty + particle tracker: guard, pre-filter, top-3 rerank, board refill (`hybrid_rerank_refill`, arena v6) |
| [2026-12-07-misty-fixes](2026-12-07-misty-fixes/README.md) | Hybrid | Arena-loss fixes as switches (`fix_*`), without and with the refill |
| [2026-12-07-extra-caution](2026-12-07-extra-caution/README.md) | Hybrid | `hrr_extra_safe` (caution after a rebuild, heavy guard 10%, thin trigger) vs `hybrid_rerank_refill` |
| [2026-12-07-rebuild-prior](2026-12-07-rebuild-prior/README.md) | Hybrid | Learned piece-placement table for particle rebuilds (`hybrid_rerank_refill_rp`, `bot/data/rebuild_prior.json`) |
| [2026-12-07-rebuild-study](2026-12-07-rebuild-study/README.md) | Hybrid | History-weighted rebuild and proactive top-up of thin particle sets (`hrr_history`, `hrr_topup`) on arena replays |
| [2026-12-07-replay-quiz](2026-12-07-replay-quiz/README.md) | Tooling | Replay quiz on real arena losses and SPRT early stopping (ADRs 0030, 0031) |
| [2026-12-07-deeper-search](2026-12-07-deeper-search/README.md) | Hybrid | Alpha-beta search over guessed boards on two cores (`hybrid_deep`, `hybrid_all_deep`): ~13x positions/s, depth 4+ (ADR 0032) |
| [2026-12-07-consolidation](2026-12-07-consolidation/README.md) | Summary | Plain-language overview of the bot line through arena v7 (`hybrid_all`), for the report (ADR 0036) |
| [2026-12-07-v8-vs-v7](2026-12-07-v8-vs-v7/README.md) | Hybrid | v8 candidates (`deep_book`, `deep_hd_book`, `deep_hd_half_book`) vs v7 with SPRT, after the hidden-danger fixes (ADR 0037) |
| [2026-12-07-stockfish-belief](2026-12-07-stockfish-belief/README.md) | Track B | `sf_all` / `sf_top8`: Stockfish scoring on v7's sampled boards vs v7 (ADR 0040) |
| [2026-12-07-stockfish-leaf](2026-12-07-stockfish-leaf/README.md) | Track B | Stockfish leaf values in v7's search (`hybrid_all_sf`) vs v7 (ADR 0041) |
| [2026-12-07-v7-first-losses](2026-12-07-v7-first-losses/README.md) | Arena review | v7's first two arena losses (Liam; ADR 0038) |
| [2026-12-08-local-testing](2026-12-08-local-testing/README.md) | Method | Oracle attacker and lost-next-turn quiz (Liam; ADR 0038) |
| [2026-12-08-obscuro-vs-v7](2026-12-08-obscuro-vs-v7/README.md) | Track B | Upstream Misty `obscuro` vs v7: 37/38 harness, 6/6 referee games (ADR 0042) |
| [2026-12-08-misty-sf](2026-12-08-misty-sf/README.md) | Track B | `misty_sf` and the `msf_*` ablation (ADR 0050) |
| [2026-12-08-oracle-suite](2026-12-08-oracle-suite/README.md) | Method | Azure oracle suite: each candidate vs `oracle_attacker` (ADRs 0045, 0048) |
| [2026-12-08-round-robin-cloud](2026-12-08-round-robin-cloud/README.md) | Method | Cloud round-robin of the Dec 8 candidates, Bradley-Terry Elo (ADRs 0045, 0048, 0053) |
| [2026-12-08-v7-review](2026-12-08-v7-review/README.md) | Arena review | v7 arena losses classified (hidden attackers, unseen checks, openings), replay quiz of sf_all, deep_book, sf-leaf and Obscuro on them; first arena games of sf_all (v9) and misty_sf (v10) |

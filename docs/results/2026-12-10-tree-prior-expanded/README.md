# Larger observation-policy training run

This experiment changes the training corpus and gives the existing optimizer more iterations. It uses the same observation features, conditional softmax, L2 strength of 4, and 5% uniform mixture as the [original experiment](../2026-12-10-tree-priors/README.md). The 62 v21 games remain the holdout. No held-out game is used for fitting or selecting the training setup.

The larger corpus starts with the original 197 games and the locally cached v16 games. Additional games come from the public course API. The sample uses a seeded shuffle within each unordered team matchup and takes one game per matchup per pass. All new games precede the start of the v21 holdout, 2026-12-10 04:24:33.898055223 UTC. The intermediate checkpoint uses the first 200 successfully cached sample games. The full checkpoint uses the first 420. The training outputs list exact game IDs.

## Reproduction

Run from the v16-hidden-test checkout. This run used an Apple M5 Pro and Python 3.12. The downloader uses sequential requests spaced at least 1.08 seconds apart.

    python3 -m harness.download_observation_corpus replays/observation-policy-expanded --before 2026-12-10T04:24:33.898055223+00:00 --games 420
    OPENBLAS_NUM_THREADS=1 python3 -m harness.train_observation_policy ../fog-of-war-chess-bot/data ../fog-of-war-chess-bot/replays/neuman-v21 docs/results/2026-12-10-tree-prior-expanded/policy-expanded.json.gz --extra-training ../fog-of-war-chess-bot/replays/neuman-v16 --extra-training replays/observation-policy-expanded --reference bot/data/observation_policy.json.gz --iterations 350 > docs/results/2026-12-10-tree-prior-expanded/training-expanded.json
    python3 -m harness.tree_prior_replay ../fog-of-war-chess-bot/replays/neuman-v21 --models observation --workers 8 --weights docs/results/2026-12-10-tree-prior-expanded/policy-expanded.json.gz > docs/results/2026-12-10-tree-prior-expanded/beam-expanded.jsonl
    python3 docs/results/2026-12-10-tree-prior-expanded/summarize.py > docs/results/2026-12-10-tree-prior-expanded/beam-summary.json

The public game listing can change between runs. Reuse the [saved sample manifest](sample.json) or the exact training IDs for replication. The 420 cached public games are from 420 distinct matchups and span Dec 9 16:39 through Dec 10 04:22 UTC. The fixed-width beam evaluation uses recorded moves and observations at widths 48, 144 and 432. It intentionally omits deadlines to isolate how the new weights affect ranking.

The intermediate run uses the same fit command with only the first 200 sampled replays in its final training directory. The output records the IDs after merging and deduplication. To evaluate its tree reconstruction:

    python3 -m harness.tree_prior_replay ../fog-of-war-chess-bot/replays/neuman-v21 --models observation --workers 8 --weights docs/results/2026-12-10-tree-prior-expanded/policy-interim.json.gz > docs/results/2026-12-10-tree-prior-expanded/beam-interim.jsonl
    python3 docs/results/2026-12-10-tree-prior-expanded/summarize.py --beam docs/results/2026-12-10-tree-prior-expanded/beam-interim.jsonl > docs/results/2026-12-10-tree-prior-expanded/beam-summary-interim.json

## Held-out move prediction

**Verified.** The training sets contain 197, 429 and 649 distinct games. The two larger fits converged in 175 and 221 L-BFGS-B iterations, respectively. All three were scored on the same 2,643 opponent moves from 62 games.

| Checkpoint | Training games | Training moves | Mean negative log likelihood | Top-1 |
|---|---:|---:|---:|---:|
| Original | 197 | 14,511 | 2.6554 | 28.07% |
| Intermediate | 429 | 34,338 | 2.5873 | 29.28% |
| Expanded | 649 | 53,392 | 2.5589 | 29.97% |

The expanded checkpoint changed held-out log loss by −0.0965 per move versus the original, with a 95% paired game-bootstrap interval of [−0.1225, −0.0755]. The largest change was in plies 0–19, from 2.132 to 1.974. Both larger checkpoints are saved separately from the registered candidate's weights.

## Fixed-width beam replays

**Verified.** Each new checkpoint completed 186 replay runs across 62 games and three widths. The table shows counts at ply 20 and coverage of a real attacker immediately before the final move across all 33 king-capture losses. At width 432 and ply 30, the original checkpoint retained the true position in 31/61 games, the intermediate in 33/61, and the expanded in 35/61.

| Width | Checkpoint | True board at ply 20 / 62 | True board in top six / 62 | Fatal attacker represented / 33 |
|---:|---|---:|---:|---:|
| 48 | Original | 35 | 28 | 2 |
| 48 | Intermediate | 37 | 26 | 1 |
| 48 | Expanded | 37 | 31 | 1 |
| 144 | Original | 39 | 27 | 3 |
| 144 | Intermediate | 38 | 25 | 3 |
| 144 | Expanded | 41 | 31 | 2 |
| 432 | Original | 41 | 26 | 3 |
| 432 | Intermediate | 43 | 25 | 4 |
| 432 | Expanded | 44 | 31 | 5 |

The expanded policy still failed on fk4l4bkj. It ranked the true board ninth after 5.Bd3 at width 432, dropped it after 6.Qe2, and emptied the beam after ply 14. The original trained policy kept the true board through ply 12. The overall rank gains are compatible with occasional regressions on particular games.

The fixed-width results omit the arena clock and measure belief reconstruction using recorded moves. They do not measure live search availability or game win rate.

## Candidate package and timed preflight

The expanded checkpoint is registered as msf_om2tg_hidden_tree_observation_expanded. It uses the same live tree budgets and recovery logic as the original observation policy. The package includes the exact trained checkpoint. The default launcher retains the capture model.

    bash scripts/package.sh msf_om2tg_hidden_tree_observation_expanded dist/v21-observation-expanded.zip
    python3 -m harness.tree_prior_timed ../fog-of-war-chess-bot/replays/neuman-v21 bot/data/observation_policy.json.gz docs/results/2026-12-10-tree-prior-expanded/policy-expanded.json.gz
    python3 -m harness.tree_prior_timed ../fog-of-war-chess-bot/replays/neuman-v21 bot/data/observation_policy.json.gz docs/results/2026-12-10-tree-prior-expanded/policy-expanded.json.gz --plies 32

The timed check samples 16 replay IDs using seed 21 and alternates policy order by game. It supplies the recorded moves, observations and clocks to the production history preflight and applies the same deadlines as the agent. It measures preflight alone on macOS. Tree search and match outcomes are outside this check. White's initial decision has no opponent history and is excluded. The first 32-ply run overlapped local packaging work, so we repeated it with the package build finished.

**Verified package checks.** The ZIP passed its integrity check and contains weights byte-identical to the expanded checkpoint. The extracted launcher replied ready and played c7c6 on its first recorded input turn, using local Stockfish. The policy, tree and protocol suites passed all 31 focused tests.

| Local check | Policy | Snapshots ready | True board present | True board in top six | Timeouts |
|---|---|---:|---:|---:|---:|
| Through ply 20 | original | 159/160 | 147/160 | 132/160 | 1 |
| Through ply 20 | expanded | 160/160 | 148/160 | 135/160 | 0 |
| Through ply 32 | original | 239/256 | 198/256 | 174/256 | 17 |
| Through ply 32 | expanded | 233/256 | 193/256 | 174/256 | 23 |
| Through ply 32, repeat | original | 239/256 | 198/256 | 174/256 | 17 |
| Through ply 32, repeat | expanded | 234/256 | 194/256 | 175/256 | 22 |

## Full-game timed preflight

The same 16 sampled games were replayed to their recorded endings, which ranged from ply 36 to ply 130. Four local workers ran independent game pairs. Within each pair, both policies used the same moves, observations and recorded clocks. Snapshot readiness measures completed preflight only. The search itself was outside the benchmark. The clock guard skipped 74 turns per policy, including 71 at ply 65 or later. Skipped turns are excluded from attempted counts.

    python3 -m harness.tree_prior_timed ../fog-of-war-chess-bot/replays/neuman-v21 bot/data/observation_policy.json.gz docs/results/2026-12-10-tree-prior-expanded/policy-expanded.json.gz --full-game --workers 4 > docs/results/2026-12-10-tree-prior-expanded/timed-preflight-full.jsonl

| Plies | Policy | Attempted | Snapshots ready | True board present | True board in top six | Timeouts |
|---|---|---:|---:|---:|---:|---:|
| 1-32 | original | 256 | 237 | 198 | 174 | 19 |
| 1-32 | expanded | 256 | 232 | 193 | 174 | 24 |
| 33-64 | original | 213 | 106 | 53 | 37 | 107 |
| 33-64 | expanded | 213 | 97 | 62 | 43 | 116 |
| 65+ | original | 89 | 6 | 4 | 4 | 83 |
| 65+ | expanded | 89 | 8 | 4 | 4 | 81 |
| Full | original | 558 | 349 | 255 | 215 | 209 |
| Full | expanded | 558 | 337 | 259 | 221 | 221 |

The expanded policy put the true position in the top six on six more turns in full-game preflight. It timed out on twelve more turns. After ply 64, both policies put the true board in the top six on four of 89 attempted turns.

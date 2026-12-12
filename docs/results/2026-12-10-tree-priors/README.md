# Opponent move priors on NeuMan v21 replays

**Verified setup.** The holdout contains all 62 completed games in the local v21 arena snapshot from Dec 10. The training corpus is 197 unique completed public games from Dec 1–8. The game ID sets are disjoint. The held-out move evaluation scores only opposing players' decisions. The model uses public mover views and past own moves. The referee reconstructs the legal menu and verifies the observed view.

The beam experiment feeds the v21 side's recorded views and own moves into the submission's tree update. Each fixed-width run continues until its beam first empties. We disable deadlines, use widths 48, 144 and 432, and retain full histories as the submitted root tree does. Rank compares piece placement, side to move, castling, relevant en passant, and halfmove clock. Empty beams count as misses at later plies. For final threat coverage, we match the square and piece type of at least one actual attacker when replaying the fatal move on the preceding beam.

Run from the v16-hidden-test checkout.

    python3 -m harness.tree_prior_replay ../fog-of-war-chess-bot/replays/neuman-v21 > docs/results/2026-12-10-tree-priors/baselines.jsonl
    OPENBLAS_NUM_THREADS=1 python3 -m harness.train_observation_policy ../fog-of-war-chess-bot/data ../fog-of-war-chess-bot/replays/neuman-v21 bot/data/observation_policy.json.gz > docs/results/2026-12-10-tree-priors/training.json
    python3 -m harness.tree_prior_replay ../fog-of-war-chess-bot/replays/neuman-v21 --models observation --widths 48 144 432 --workers 6 --weights bot/data/observation_policy.json.gz > docs/results/2026-12-10-tree-priors/candidate.jsonl
    python3 -m harness.tree_prior_replay ../fog-of-war-chess-bot/replays/neuman-v21 --models capture features observation --workers 6 --weights bot/data/observation_policy.json.gz --retained-results docs/results/2026-12-10-tree-priors/baselines.jsonl docs/results/2026-12-10-tree-priors/candidate.jsonl > docs/results/2026-12-10-tree-priors/threats.jsonl

Runs used an Apple M5 Pro with Python 3.12. The optimizer converged after 122 iterations on 14,511 training moves. Held-out results cover 2,643 opponent moves.

| Prior | Mean negative log likelihood | Top-1 accuracy |
|---|---:|---:|
| Capture | 3.155 | 14.8% |
| Fitted full-board features | 2.812 | 21.8% |
| Observation-conditioned | 2.655 | 28.1% |

The new candidate is selectable as msf_om2tg_hidden_tree_observation. The default agent retains capture weighting. Fixed-width, deadline-free results do not establish how many worlds survive under the online preparation budget or whether the candidate wins more games.

## Fixed-width reconstruction results

The counts below are out of 62 at ply 20 and 61 at ply 30. Top six counts matter because the live tree uses at most six histories after belief preparation.

| Width | Prior | True board at ply 20 | True board in top six at ply 20 | Beam nonempty at ply 20 | True board at ply 30 |
|---:|---|---:|---:|---:|---:|
| 48 | Capture | 1 | 0 | 27 | 1 |
| 48 | Fitted features | 18 | 12 | 35 | 12 |
| 48 | Observation-conditioned | 35 | 28 | 55 | 22 |
| 144 | Capture | 5 | 0 | 28 | 2 |
| 144 | Fitted features | 26 | 15 | 47 | 20 |
| 144 | Observation-conditioned | 39 | 27 | 59 | 27 |
| 432 | Capture | 6 | 1 | 37 | 4 |
| 432 | Fitted features | 33 | 15 | 53 | 23 |
| 432 | Observation-conditioned | 41 | 26 | 60 | 31 |

In fk4l4bkj, the width-432 observation policy ranked the true board ninth after 5.Bd3 and 392nd after 6.Qe2. The fitted features and capture priors first lost the true board at plies 11 and 9. The observation policy kept it through ply 12, lost it at ply 13, and had an empty beam by ply 15. The candidate still ran out of worlds before the fatal move.

**Verified checks.** The policy, tree and protocol suites passed. The package contains the learned weights and starts successfully. The repo-wide leakage test fails on the existing fow_chess import in misty_sf_agent.py. The same leakage test fails against the unmodified submitted ZIP.

## Fatal threat coverage

All 33 king-capture losses count at each width. An empty pre-move beam counts as a miss. Coverage is measured across the full beam.

| Prior | Width 48 | Width 144 | Width 432 |
|---|---:|---:|---:|
| Capture | 0 / 33 | 0 / 33 | 0 / 33 |
| Fitted features | 0 / 33 | 2 / 33 | 3 / 33 |
| Observation-conditioned | 2 / 33 | 3 / 33 | 3 / 33 |

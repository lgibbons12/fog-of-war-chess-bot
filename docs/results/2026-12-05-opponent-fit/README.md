# Opponent-model fit on arena replays (Step 4 Parts C and D): starter weights

The first fit of the v2 feature model (`bot/opponent_model.py`) and the offline scores of `uniform` and `capture` for comparison. This is the **starter** fit, from the 1,513 replays downloaded by 2026-12-05 ~22:00 UTC out of a planned 10,000. A refit on the full download follows.

**Machine:** Windows 11 dev laptop (Dell XPS, 22 logical cores), Python 3.11, numpy 2.3.5 (dev-only).

## Commands (repo root)

```sh
python -m transformer_bot.download_replays --count 10000 --pages 100 --output data/arena    # still running
python -m harness.fit_opponent_model --data data/arena --out <dir> --workers 20     # -> starter/
python -m harness.opponent_score --model uniform --workers 4                        # -> score_uniform.txt
python -m harness.opponent_score --model capture --workers 4                        # -> score_capture.txt
```

## Files

- `starter/weights.json`: the fitted weights, pasted into `V2_WEIGHTS`.
- `starter/fit.json`: data sizes, the fit cutoff time, and Newton iterations.
- `starter/held_out.txt`: the held-out score of these weights.
- `score_uniform.txt`, `score_capture.txt`: the existing models on the same kind of split.

## Split (ADR 0022)

Games are sorted by `createdAt`. The fit used the oldest 80% (1,185 games; cutoff 2026-12-05 19:50:25 UTC), subsampled deterministically to 99,992 positions and 3,047,747 candidate moves. Scores use the newest 20% plus all NeuMan games. The held-out set grew from 328 to 368 games between runs, because the download was still adding replays, so the rows below come from slightly different held-out sets. The refit will freeze the data first.

## Results (verified)

Held-out mean −log p(actual move) per move (lower is better), with 95% bootstrap CIs over games:

| Model | Held-out games | nll | nll − uniform | top-1 |
|---|---|---|---|---|
| `uniform` | 362 | 3.324 | 0 | 0.041 |
| `capture` (Step 3) | 368 | 3.126 | −0.196 [−0.207, −0.184] | 0.169 |
| **`features` (starter v2)** | 328 | **2.851** | **−0.479 [−0.501, −0.458]** | **0.213** |

- **Gate item 1 (offline) passes for the starter weights.** The paired CI against `uniform` excludes 0 by a wide margin.
- **The fitted weights read like plausible chess** (assumed; this is an interpretation):
  - large positive: castle +2.87, develop +1.42, capture +1.33 (+0.54 per pawn of captured value), promotion +1.26, escape +0.99, check +0.50;
  - negative: moving to an attacked square −1.04; every non-pawn piece −0.5 to −0.85 relative to pawn moves.
  - `king_approach` is slightly positive (+0.08) and `near_king` negative (−0.25). Arena opponents don't visibly rush the king in this feature set.
- **Newton converged in 7 iterations,** and the training nll fell monotonically from 3.333 to 2.871.

## Used by

- `docs/log.md` § Step 4.
- `docs/results/2026-12-05-v2-starter-gate/` (gameplay gate of these weights).

## Full-data refit (verified; these weights are now `V2_WEIGHTS`)

`data/arena/` ended with 10,105 replays: the downloader's final run listed 9,992 games, and the earlier interrupted runs had already saved some newer ones. All 10,105 passed frame-by-frame verification. The one skipped file is the downloader's `manifest.json`. Command:

```sh
python -m harness.fit_opponent_model --data data/arena --out docs/results/2026-12-05-opponent-fit/full --workers 16 --max-positions 300000
python -m harness.opponent_score --model uniform --workers 16     # -> full/score_uniform.txt
python -m harness.opponent_score --model capture --workers 16     # -> full/score_capture.txt
```

The fit used 300,669 positions from 7,871 games (the oldest 80%). It's scored on the same frozen held-out set for every row: 2,234 games and 177,148 moves.

| Model | nll | nll − uniform | top-1 |
|---|---|---|---|
| `uniform` | 3.318 | 0 | 0.042 |
| `capture` | 3.127 | −0.191 [−0.195, −0.187] | 0.165 |
| **`features` (full fit)** | **2.851** | **−0.467 [−0.475, −0.459]** | **0.210** |

- **The weights barely moved from the 1,185-game starter fit.** For example, castle went from 2.87 to 2.94, capture from 1.33 to 1.32, and `to_attacked` from −1.04 to −1.00. The model is stable, and more data of this kind is unlikely to change it much (assumed).
- The gameplay gate in `docs/results/2026-12-05-v2-starter-gate/` used the starter weights. Since the two weight sets are this close, I'd expect the same gate result for the full fit, but that's assumed, not rerun.

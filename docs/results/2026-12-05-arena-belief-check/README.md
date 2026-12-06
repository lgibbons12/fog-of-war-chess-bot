# Arena belief check: v1 vs v2 particle beliefs on all 712 NeuMan arena games

Does the fitted opponent model (v2, `features`) give the particle tracker better beliefs on **real arena positions** than `uniform` (v1)? This is the most arena-like offline test we have: our own arena games, rerun with each agent's tracker, scored against the true boards.

**Machine:** Windows 11 dev laptop, 20 workers, Python 3.11. **Data:** all 712 NeuMan games as of 2026-12-05 (v1 only, unseeded on the arena), fetched with `harness/arena_fetch_team.py` into `data/arena-neuman/` (gitignored).

## Commands (repo root)

```sh
python -m harness.arena_fetch_team --player 2495f56711c3fd61a6b981c4fea890b4 --out data/arena-neuman
python -m harness.arena_diagnose data/arena-neuman --player 2495f56711c3fd61a6b981c4fea890b4 \
  --out docs/results/2026-12-05-arena-belief-check/particle_ev100 --agent particle_ev100 --seed 0 --workers 20
python -m harness.arena_diagnose data/arena-neuman --player 2495f56711c3fd61a6b981c4fea890b4 \
  --out docs/results/2026-12-05-arena-belief-check/particle_ev100_features --agent particle_ev100_features --seed 0 --workers 20
```

**Method** (same as `docs/results/2026-11-29-arena-first-30/` § Diagnosis): each agent is fed our side's observations and scores every move as it normally would, but plays the recorded move, so both agents' beliefs follow the same real game. v2 here uses the full-data weights (`docs/results/2026-12-05-opponent-fit/` § Full-data refit). One particle seed per agent. Raw records are in `*/diagnosis.jsonl.gz` (gzipped; stderr in `*.stderr.gz`), and the tables in `*/diagnosis.md`.

## Results (verified; 712 games, 17,955 decisions, 554 losing moves)

**Calibration of the chosen move's `p_loss`** (particles mode):

| Predicted `p_loss` | v1 moves | v1 actual loss rate | v2 moves | v2 actual loss rate |
|---|---|---|---|---|
| 0 | 15,534 | 0.59% | 15,672 | 0.63% |
| (0.01, 0.05] | 1,006 | 9.3% (mean predicted 2.8%) | 958 | 9.4% (mean predicted 2.8%) |
| (0.05, 0.2] | 900 | 17.3% (mean predicted 10.6%) | 839 | 18.6% (mean predicted 10.5%) |
| > 0.2 | 480 | 43.5% (mean predicted 51.2%) | 451 | 45.2% (mean predicted 51.0%) |

**How the 554 losses break down** (overlapping categories):

| Cause | v1 | v2 |
|---|---|---|
| No truly safe move was left | 179 | 179 |
| The true attacker had zero particle weight | 227 | 220 |
| The losing move had `p_loss` = 0 | 92 | 99 |

## Findings

- **The fitted opponent model doesn't improve beliefs on real arena games** (verified). Calibration and attacker coverage are within noise of v1's. This matches the local gate, where v2 tied v1.
- **Over the full 712 games the arena miscalibration is smaller than the first 30 games suggested,** but still large. Moves rated 1–5% risk lose 9.3% of the time (3.3× the prediction; locally the rate was 3.7%). The 30-game figure of 18.8% was a small sample.
- **Coverage is the biggest single failure:** in 41% of losses (227 of 554), no particle had the attacking piece on its square. **32% of losses (179) came with no safe move left,** meaning the game was already lost earlier.
- **Why a better move model doesn't help** (unverified hypotheses):
  1. Filtering by observation dominates: which children survive is decided by what we see, and the model only reweights them.
  2. After depletion, particles are regenerated from the possibility tracker uniformly, without the model.
  3. With 64 particles and resampling, the rare boards where an attacker sneaks up get dropped whatever their weight.

  Particle count and regeneration are the likelier levers. n = 256 was the one ablation with a real local gain (+0.030, Step 3), but it's over the time budget.

## Used by

- ADR 0023; `docs/log.md` § Step 4.

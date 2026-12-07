# Hybrid Misty: rerank, board refill and fix variants (Dec 7, 2026)

Misty (PR 3) with β 10's particle tracker bolted on. The code is on branch `hybrid-refill-dec7` (the patches in `PATCHES.md` were applied as commits on top of a merge of β 10 Part B, c9a66b8, and PR 3, c592600).

- **Arena agent:** `hybrid_rerank_refill`, uploaded as NeuMan v6 in its diag build `hybrid_rerank_refill_diag` (same play, plus one `HDIAG` stderr line per move; parse with `scripts/parse_diag.py`). Package with `scripts/package.sh hybrid_rerank_refill_diag`.
- **Files here:**
  - [PLAN.md](PLAN.md): the hybrid design plan.
  - [RESULTS.md](RESULTS.md): overnight test of the guard, pre-filter and top-3 rerank variants (no refill).
  - [refill-runs/](refill-runs/README.md): the board-refill test (`hybrid_rerank_refill`, `fix_all_refill`).
  - [runs/stats-table.txt](runs/stats-table.txt): per-match game stats from the overnight runs.
  - [PATCHES.md](PATCHES.md): how the patches were built and applied (historical; they are now commits).
  - `scripts/`: helper scripts used during the runs (invariant checks, belief-replay and rewind summaries, guard state at losing moves). They expect the run folders, which are not committed.
- **Not committed:** stderr logs, per-game summaries (`*.jsonl`) and replays. They stay in the project's shared folder.

## Headline numbers (verified, seed 0, 180+2 clock, 4-core cloud box)

| Match | Games | Score [95% CI] |
|---|---:|---|
| `hybrid_rerank` vs Misty (no refill, seeds 0+1) | 400 | 0.560 [0.511, 0.608] |
| `hybrid_rerank_refill` vs β 10 (`particle_ev100_prior10`) | 200 | **0.787 [0.726, 0.839]** |
| `fix_all_refill` vs Misty | 50 | 0.740 [0.604, 0.841] |

- The refill removes Misty's blind phase (0 blind decisions in the smoke games), which is where almost all losses came from (see `../2026-12-07-arena-loss-analysis/`).
- `hybrid_rerank_refill` vs Misty (seed 0, 100 pairs) was started but its output file is empty: **unverified**, no result.
- `hrr_rewind` and `hrr_cautious` (rewind tracker, caution after a rebuild) are on the branch but have no recorded results here.

Related: [misty-fixes](../2026-12-07-misty-fixes/README.md), [arena-loss-analysis](../2026-12-07-arena-loss-analysis/README.md). No ADR yet; RESULTS.md carries a draft (numbers 0025–0027 collide between branches and need sorting out).

## Evening additions (Dec 7)

- [COMBINED.md](COMBINED.md): `hybrid_all` / `hybrid_all_diag`, every component on top of `hybrid_rerank_refill`. Code only, **not tested in games yet**.
- New variants on the branch: `hrr_extra_safe` ([extra-caution](../2026-12-07-extra-caution/README.md)), `hybrid_rerank_refill_rp` ([rebuild-prior](../2026-12-07-rebuild-prior/README.md)), `hrr_history` and `hrr_topup` ([rebuild-study](../2026-12-07-rebuild-study/README.md)), plus the [replay quiz and SPRT early stopping](../2026-12-07-replay-quiz/README.md) in `harness/`.
- [../../TEST-LOG.md](../../TEST-LOG.md): running log of every test on Dec 7.

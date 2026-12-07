# Hybrid Misty overnight test: results (Dec 7, 2026)

Asked for by AJ on Dec 7 at about 1:45 AM ET. Plan: [README.md](README.md). Raw runs: [runs/](runs/). Code: [code/](code/) (patch on a local merge of c9a66b8 and PR 3 head c592600; not pushed).

Labels: **verified** means measured here; **assumed** means inferred.

## Short version

- **The top-3 rerank is the only version with a measurable edge over plain Misty: 0.560 [0.511, 0.608] over 400 games (verified).** The soft pre-filter is 0.519 [0.470, 0.567], and the safety filter on its own is 0.501. Neither is distinguishable from Misty.
- **Against other opponents, none of the versions beats Misty** (seed 0 only, verified): vs hunter, pre-filter 0.558 and rerank 0.512 (Misty earlier 0.588); vs β 10, 0.462 and 0.470 (Misty earlier 0.470).
- **Why the safety filter barely helps (verified):**
  - In every lost game where a safe move existed (838 losses), the filter was silent on the losing move. Our possibility tracker said *every* move might leave the king open, so there was nothing to filter.
  - In 96% of those losses, Misty's board list was already empty, so it was playing blind.
- **So the two fixes the plan ranked next are the ones that matter:**
  1. Refill Misty's boards from particles.
  2. When no move is fully safe, pick the move with the lowest *chance* of losing the king (β 10's `p_loss`), instead of passing Misty's choice through unchanged.

## Results (verified; 100 pairs per seed, 180+2 clock, 4-core cloud box, 0 errors in 2,200 games)

| Match | Seed 0 | Seed 1 | Pooled [95% CI] |
|---|---|---|---|
| rerank vs Misty | 0.545 | 0.575 | **0.560 [0.511, 0.608]** (400) |
| pre-filter vs Misty | 0.562 | 0.475 | 0.519 [0.470, 0.567] (400) |
| filter only vs Misty | 0.507 | 0.495 | 0.501 [0.452, 0.550] (400) |
| pre-filter vs rerank | 0.517 | — | (200) |
| pre-filter / rerank vs hunter | 0.558 / 0.512 | — | (200 each) |
| pre-filter / rerank vs β 10 | 0.462 / 0.470 | — | (200 each) |

Seed 2 and seed 1 of the last five matches were not run. AJ was asked whether to continue; the recommended option, to stop after seed 1 vs Misty, was taken by default. The seed-1 pre-filter-vs-rerank run was stopped partway and is not counted.

**Game stats** (verified, `runs/stats-table.txt`; built with `misty-vs-particle-analysis/scripts/harness_stats.py`):

| | Misty (as the opponent here) | Hybrids | β 10 |
|---|---|---|---|
| Hidden checks escaped | 49–54% | **57–64%** | 70% |
| Pieces lost for nothing by ply 60 | 12–13 | 14–21 (vs hunter or β 10: ~19–21) | 21 |
| Games where Misty's board list emptied | 75–80% | 74–89% | — |
| Think per move | 0.84–0.89 s | 0.61–0.90 s, max 2.4–2.9 s | 0.07 s |

- The filter does raise the hidden-check escape rate by about 8 points (verified), but that isn't enough to move the score.
- **Where losses come from** (`runs/losing-move-guard.txt`, verified): of 909 hybrid losses by king capture, 71 had no safe move at all. In the other 838, the filter was silent at the losing move (every move was "possibly exposed"), and Misty's list was empty in 810 of them.
  - **Assumed:** "silent" means no move was fully clean. The record can't tell that apart from "all moves clean", but the latter would mean the tracker missed a real attacker hundreds of times, which is not plausible.

## What this means for the plan

- **Keep:** the top-3 rerank (small real edge head to head).
- **Change the filter:** when no move is fully clean, rank Misty's roots by `p_loss` (or by the number of possible attackers) instead of letting Misty's pick through. That is exactly the situation in which we lose.
- **Next build:** the board refill. The blind phase is where nearly all of these losses happen.
- **Don't ship any of these three to the arena yet.** None beats Misty against hunter or β 10.

## ADR draft (number to be assigned; 0025–0027 already collide between branches)

**Title:** Hybrid Misty with a worst-case king filter: filter alone not adopted; top-3 rerank kept for further work.
**Status:** Proposed. **Decided by:** Claude Code (AJ asked for the test).
**Decision:** don't adopt the filter on its own. Keep the rerank as a component. Make "lowest p_loss when nothing is clean" the next filter change. Build the board refill next.
**Evidence:** the tables above; raw outputs in `/mnt/project-files/hybrid-design/runs/`.

## Dec 7 afternoon/evening: the board refill (verified; seed 0; 0 errors in every run)
| Match | Games | Score [95% CI] |
|---|---:|---|
| `hybrid_rerank_refill` vs Misty | 92 (stopped early) | 0.766 [0.67, 0.84] |
| `hybrid_rerank_refill` vs β 10 | 50 | 0.810 [0.681, 0.895] |
| `fix_all_refill` vs Misty | 50 | 0.740 [0.604, 0.841] |
| `fix_all_refill` vs `hybrid_rerank_refill` | 50 | 0.570 [0.433, 0.697] |
| `hrr_rewind` vs `hybrid_rerank_refill` | 50 | 0.560 [0.423, 0.688] |
Replay studies: `belief-replay/`, `rebuild-replay/`, `rewind-replay/` (see TEST-LOG.md). The refill removed blind play (0% of moves vs ~40%). Rewind and the combined fixes both lean better than the baseline but need ~200 games (or the SPRT early stop) to confirm.

# Arena-loss fixes on Misty: build and test (Dec 7, 2026)

> On branch `hybrid-refill-dec7` the patch below is folded into the commit "Merge fix_all switches with the board refill" (agents `fix_heavy`, `fix_risk`, `fix_calm`, `fix_clock`, `fix_ties`, `fix_all`, `fix_all_refill`). Run outputs (`runs/`) are not committed; they stay in the project's shared folder.

Asked for by AJ on Dec 7 at about 1:10 PM ET. Fixes come from [../2026-12-07-arena-loss-analysis/README.md](../2026-12-07-arena-loss-analysis/README.md) (#2 to #6; #1, the board refill, is in the thread "Build and test hybrid Misty variants").

## What was built (code: `code/0001-*.patch`, on top of `../hybrid-design/code/0001-*.patch`; not pushed)

Every variant is the overnight top-3 rerank hybrid (`hybrid_rerank`, 0.545 vs Misty on seed 0) plus one switch. "The boards" are the 64 weighted particle boards, which are current at decision time.

| Agent | Fix | Rule |
|---|---|---|
| `fix_heavy` | 2 | Drop a queen or rook capture of a cheaper piece if an enemy piece attacks the square after the move in more than 25% of the boards. |
| `fix_risk` | 3 | When no move is fully clean by the worst-case check, keep only the moves whose chance of losing the king (over the boards) is within 2 points of the lowest. |
| `fix_calm` | 4 | Unless the king is under threat (visible attacker, or attacked in more than 5% of the boards), drop non-castling king moves and moves of a piece that shields the king from a hidden square or a visible enemy slider. Captures count as a reason. |
| `fix_clock` | 5 | About 2.5 s a move (3 s middlegame, 4.5 s when the king is under threat, 1 s in the first 8 plies), 15 s reserve, 0.3 s max below 20 s. Search limits raised (16 boards, 800 expansions) so it can use the time. |
| `fix_ties` | 6 | Seeded random tie-break instead of alphabetical move text. |
| `fix_all` | 2-6 | All of the above. |

Each filter only removes moves when at least one is left.

## Checks before the runs (verified)

- 22 Misty, leakage and determinism tests pass.
- 14 strict-mode smoke games vs Misty (2 per variant, `code/smoke.py`): 0 errors, every filter returns a non-empty subset. Max think: 1.9 s for the 0.8 s variants, 3.05 s for `fix_clock`/`fix_all`.
- Note (verified in smoke): the clock fix only adds time while Misty still has boards to search. Once Misty is blind, it plays in ~0.2 s regardless.

## Results (verified; seed 0, 180+2 clock, 4 workers on a 4-core cloud box, 0 errors)

All runs here are **without the board refill**. Plan changed twice at AJ's request: the individual queue was stopped, and only the all-fixes version was run, 25 pairs (50 games) per opponent.

| Match | Games | Score [95% CI] | W/D/L | Draws by repetition | Think mean / max | Lowest clock |
|---|---:|---|---|---:|---|---:|
| `fix_all` vs Misty | 50 | 0.570 [0.433, 0.697] | 19/19/12 | 18 | 1.68 s / 4.55 s | 49 s |
| `fix_all` vs β 10 | 50 | 0.450 [0.321, 0.587] | 17/11/22 | 11 | 1.10 s / 4.57 s | 154 s |
| `fix_heavy` vs Misty (stopped partway) | 71 | 0.62 (not pair-balanced) | | | | |
| for reference: `hybrid_rerank` vs Misty (overnight) | 200 | 0.545 [0.476, 0.613] | 84/50/66 | 50 | 0.84 s / 2.9 s | |
| for reference: `hybrid_rerank` vs β 10 (overnight) | 200 | 0.470 | | | | |

- **Without the refill, all fixes together barely move the score** (0.570 vs 0.545 against Misty; 0.450 vs 0.470 against β 10; both well inside the noise).
- **Draws went up** against Misty (36% vs 25% for rerank alone). Assumed: the king-calm filter removes most moves in quiet positions, which encourages shuffling. Random ties did not stop it.
- The clock fix doubled think time (1.7 s mean, 4.6 s max) and stayed safe: the lowest clock at any point was 49 s.
- Lowest clock is estimated from think times plus 2 s per move.

The `hybrid_rerank_refill` thread made its own merge of these switches with the refill (`../2026-12-07-hybrid-design/PATCHES.md (patch 0003)`); further fix tests use that and play against `hybrid_rerank_refill`.

## Runs

Commands: `runs/queue.sh` (stopped) and `runs/q2.sh`. Raw outputs, summaries and replays in `runs/`.

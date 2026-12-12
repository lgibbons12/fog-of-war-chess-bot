# Extra caution after rebuilds (hrr_extra_safe), Dec 7 2026

## Result
hrr_extra_safe vs hybrid_rerank_refill (baseline): **30 W / 0 D / 20 L in 50 games, score 0.600, 95% Wilson CI [0.462, 0.724]** (verified).
Promising but not conclusive: the range still includes 0.5. Each 10-game block scored 0.6, 0.5, 0.7, 0.6, 0.6.
0 errors or "component off" lines in stderr (only normal "particle tracker depleted" lines); max think 2.45 s/move, mean ~1.2 s (well inside 180+2).

## What the variant does (on top of hybrid_rerank_refill)
For 8 of our moves after a full particle rebuild, or any move with fewer than 8 boards:
- king-loss weight 300 instead of 100 in the rerank;
- if no move is fully safe, keep only the moves with the fewest possible hidden king attackers;
- block queen/rook captures of a cheaper piece if more than 10% of board weight says the square is guarded (normal fix_heavy uses 25%, and is off in the baseline).
Smoke check: caution was on for ~20-28% of our moves; ~16-27 heavy captures dropped per game.

## Code
Apply `/mnt/project-files/hybrid-design/code/0001..0004` (see that README), then `code/0005-hrr_extra_safe.patch`. Registry name `hrr_extra_safe`.
Built on the hybrid thread's `hrr_cautious` (0004), adding the heavy-capture block and the thin-boards trigger.

## How it was run
4-core cloud box. Blocks of 5 pairs, one seed each (0-4):
`.venv/bin/python -m harness.cli hrr_extra_safe hybrid_rerank_refill --pairs 5 --seed S --workers 4 --summary runs/summaries`
Early stop rule (`code/ec_pool.py`): after >=20 games stop if the CI excludes 0.5 or its top is below 0.55; it did not trigger, so all 50 ran (~50 min).
Raw: `runs/cli_seed*.txt`, `runs/summaries/*.jsonl`, `runs/stderr_seed*.txt.gz`.

## Next
To settle it: ~100 more games (or early-stop run), plus a check vs Misty and on the arena-loss replay quizzes. Not uploaded, not pushed.

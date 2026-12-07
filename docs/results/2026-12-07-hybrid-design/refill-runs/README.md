# Board refill test (Dec 7, 2026), in progress

Agent `hybrid_rerank_refill` = overnight `hybrid_rerank` (safety filter + top-3 rerank) plus a refill: whenever Misty's board list has fewer than 8 boards (including empty), top it up with up to 64 distinct β 10 particle boards, highest weight first. Code: `../code/0002-*.patch` on top of `../code/0001-*.patch`.

Pre-flight (verified): 22 Misty/determinism/leakage tests pass. 8 strict smoke games (vs Misty and β 10): 0 errors; **0 moves played blind** (Misty's list never empty at a decision; 23–60 searched moves per game); 2–9 refills per game; max think 2.0 s. A first smoke run caught a bug (particles accessor), fixed before the runs.

Runs (100 pairs each, same seeds as the overnight rerank runs so they compare directly): vs Misty seed 0, vs β 10 seed 0, vs Misty seed 1. Live: `progress.txt`.

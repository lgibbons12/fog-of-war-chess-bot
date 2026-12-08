# 0049. Port Obscuro's hot Python paths to Rust and use both cores

- **Status:** Proposed (work in progress on `obscuro-dec7`)
- **Date:** 2026-12-08
- **Step:** Obscuro (Track B)
- **Decided by:** AJ (asked to move Obscuro to Rust/C++ and optimise for 2 cores, Dec 8 ~05:18 UTC); Claude Code (plan and this record)
- **Source:** "Build Obscuro-style bot" thread, status of 05:43 UTC Dec 8; `docs/results/2026-12-08-obscuro-vs-v7/`; ADR 0042

## Context

`obscuro` (upstream Misty, ADR 0042) is our strongest bot against v7 (37/38 locally, 6/6 referee games) and against the oracle (0.944). It spent ~4 s a move with outliers up to 24 s, and used one core.

## Decision

1. Profile on 2 pinned cores. Result: ~80% of search time is Stockfish leaf evals on one engine. Misty's pure-Python safety checks add 1 to 2.6 s a move outside the search.
2. Run leaf evals on two Stockfish engines in parallel: about 2x more search tree per move on 2 cores.
3. Port the Python safety checks into Misty's `fow_rust` crate, parallel across moves. They must match the Python exactly; tested on 1,000+ cases.
4. Add the sure-win mating fix from `misty_sf` (ADR 0050): shortest mate, no repetition, 50-move guard.
5. Spend the saved time on more search and more sampled boards. Judge by head-to-head vs today's `obscuro` at 3+2 on 2 pinned cores, plus `check_package.sh`. Keep a working zip at each step.

## Alternatives considered

- **Full rewrite in C++:** too much for the Dec 11 deadline; Misty's Rust crate is already the base.
- **Endgame tablebases (Syzygy, shakmaty-syzygy):** suggested by research, not started.

## Evidence

- **verified (thread report):** steps 1 to 3 done; step 4 in testing at 05:43 UTC. No head-to-head result yet.

## Consequences

Update this ADR with the head-to-head result, or supersede it, before an `obscuro` upload.

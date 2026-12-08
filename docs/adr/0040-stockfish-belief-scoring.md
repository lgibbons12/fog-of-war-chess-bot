# 0040. Score v7's candidate moves with Stockfish on sampled particle boards (sf_all)

- **Status:** Proposed
- **Date:** 2026-12-07
- **Step:** post-4b experiments (Track B)
- **Decided by:** Claude Code (experiment asked for by AJ; upload of `sf_all` chosen by AJ)
- **Source:** branch `stockfish-belief-dec7`, `docs/results/2026-12-07-stockfish-belief/`

## Context

v7 (`hybrid_all`) chooses moves with Misty's material-only search plus a rerank. StrangeFish2-style
engines evaluate candidate moves with Stockfish on sampled boards from the belief. AJ allowed bundling a
binary.

## Decision

Keep v7 up to its final pick, then score candidates with Stockfish 19 (official Linux universal build,
bundled in the zip, 1 thread, 64 MB hash, node-limited) on up to 16 particle boards drawn by weight:
value 1 for a king capture, 0 if our king is left capturable, else the logistic win probability of
Stockfish's score; combine 0.7 x weighted mean + 0.3 x worst board. `sf_all` scores every filtered
root at 300 nodes; `sf_top8` scores Misty's top 8 at 500 nodes. Falls back to v7's move with no engine,
under 20 s, or if no board finishes in time.

## Alternatives considered

- **Stockfish inside Misty's search** (another thread): not tested here.
- **More nodes per eval (3000):** first smoke test managed only 1-2 boards per move; 300-500 nodes fit 6-13.

## Evidence

See the results README. **Verified:** sf_all 0.950 [0.835, 0.986] and sf_top8 0.800 [0.652, 0.895] vs
v7 over 40 games each (SPRT, seed 7); fixed-length seed-8 runs in progress. **Unverified:** arena Linux behaviour.

## Consequences

Zip grows to ~81 MB. Binaries are gitignored (`scripts/fetch_stockfish.sh`). Stockfish is GPLv3; its
license ships in `bot/engine_bin/`. Next: round-robin against the other candidates and arena results.

# 0039. Allow outside code: vendor Misty (GPL-3) and bundle the Stockfish 19 binary

- **Status:** Accepted (AJ's call, Dec 7 night; recorded after the fact)
- **Date:** 2026-12-07
- **Step:** post-4b (Track B, engine-backed bots)
- **Decided by:** AJ (permission to bundle binaries and use outside code); Claude Code (this record)
- **Source:** `HANDOFF-dec7.md` (project library); ADR 0040 Context ("AJ allowed bundling a binary"); ADR 0042; ADR 0050 Consequences; coordinator relay to the Obscuro thread, Dec 8 05:18 UTC ("Outside code is allowed")

## Context

v7 lost because its own Misty port (JJ, PR 3) had dropped upstream Misty's Rust belief enumerator and Stockfish leaf evaluation (ADR 0036; `docs/results/2026-12-08-v7-review/`). The course runtime allows Python 3.14, C++ and Rust, bundled binaries, a 5-minute offline build and an 80+ MB zip. ADR 0021 had only widened the allowed Python libraries.

## Decision

1. The submission may contain outside code and binaries:
   - `bot/vendor/fow_chess` and the prebuilt `fow_rust` extension from upstream Misty (github.com/brianhliou/misty, GPL-3);
   - the official Stockfish 19 Linux x86-64 universal binary (GPL-3), bundled in `bot/engine_bin/` or `engines/` and fetched by `scripts/fetch_stockfish.sh`. Binaries stay out of git.
2. Every zip that contains them ships their licenses (`MISTY-LICENSE.txt`, `STOCKFISH-COPYING.txt`, `GPL-2.0.txt`, `credits.txt`). The report credits Misty, Stockfish and Obscuro (arXiv 2506.01242).
3. Invariant 6 in `AGENTS.md` (standard library plus listed runtimes only) is relaxed for these vendored components. The invariant-1 rule is unchanged: nothing under `bot/` sees true boards.

## Alternatives considered

- **Keep to our own code:** rejected. v3 to v7 were all built that way and stayed near the bottom of the arena (v7 9-0-15).
- **Port Misty's ideas without its code:** this is what PR 3 did, and its simplifications are what v7 lost on.

## Evidence

- **verified:** every bot that beat v7 decisively uses Stockfish, Misty's Rust belief, or both: `sf_all` 0.880 over 100 games, `obscuro` 37/38, `misty_sf` line at the top of the round-robin (ADRs 0040, 0042, 0050, 0053).
- **verified:** `sf_all` (v9) and `misty_sf` (v10) ran on the arena with these binaries with no engine errors (`docs/results/2026-12-08-v7-review/v9/`, `v10/`).

## Consequences

- Zips are ~81 MB; `fow_rust` is Linux-only, so these bots run on the Windows laptop only in Docker.
- `AGENTS.md` invariant 6 should be updated on `main` when these branches merge.

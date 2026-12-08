# 0046. Upload `sf_all` to the arena (v9) instead of `deep_book`

- **Status:** Accepted (AJ's call; superseded on the arena by 0047)
- **Date:** 2026-12-08
- **Step:** arena uploads
- **Decided by:** AJ (upload); Claude Code (this record)
- **Source:** `docs/results-dec7.md` (branch `results-dec7`); `docs/results/2026-12-07-stockfish-belief/`; `docs/results/2026-12-08-v7-review/v9/README.md`

## Context

At ~3:28 UTC Dec 8 two zips were ready: `sf_all` (ADR 0040) and `hybrid_all_deep_book` (ADR 0037). v7 was live.

## Decision

Upload `sf_all` (branch `stockfish-belief-dec7`). It became arena **v9**. Arena v8 has no rated games; assumed to be a first `sf_all` upload replaced before play, after the zip was rebuilt so "ready" returns in about 1 s (handoff).

## Alternatives considered

- **`deep_book`:** 0.850 [0.640, 0.948] vs v7 over 20 games, but still material-only scoring.
- **`sf_top8`:** 0.845 over 100 games, below `sf_all`.

## Evidence

- **verified (local):** `sf_all` vs v7: 0.950 over 40 (SPRT, seed 7), 0.880 [0.802, 0.930] over 100 (seed 8).
- **verified (arena):** 3-0-3. Lost twice to Next (2064) and once to TA Baseline P (1241), all ending in unseen checks, 2 of 3 with an escape it didn't take. Won twice against Czechmate (882) and once against TA Baseline P from 15 points down. No crashes, timeouts or Stockfish errors. ~1.6 s a move, ending with 191 to 199 s.

## Consequences

The arena showed `sf_all` kept v7's particle belief and with it v7's blind spot. Replaced by `misty_sf` within an hour (ADR 0047).

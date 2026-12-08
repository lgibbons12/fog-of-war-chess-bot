# 0048. Drop the bots built on v7's particle belief (`v8_sf`, `v8_sf_book`, `sf_all`, `sf_top8`, `deep_book`, `hybrid_all_sf`)

- **Status:** Proposed
- **Date:** 2026-12-08
- **Step:** candidate selection
- **Decided by:** Claude Code (from the round-robin; the round-robin thread had already removed them from the roster)
- **Source:** `docs/results/2026-12-08-round-robin-cloud/all-agents-0545utc.txt`, `interim-0535utc.txt`; ADRs 0037, 0040, 0041

## Context

`v8_sf` and `v8_sf_book` rebuilt `sf_all` on the real arena v7 (8f4fa91) with the arena fixes: spend the clock (32 boards), hidden-checker penalties, a heavier worst case for queen and rook moves, and a hidden-check override (`stockfish-belief-dec7`, 27e9548 and 1d654c2; the `2` builds are the final ones). Every bot in this group uses v7's 64-particle / 256-board belief.

## Decision

Stop developing and testing these six bots. Keep their code and results for the paper.

## Alternatives considered

- **Keep `v8_sf` as the safe fallback:** it is last in the round-robin, below the bot already live.

## Evidence

- **verified (round-robin, 176 games at 05:35 UTC):** `v8_sf2` −247 [−394, −132] (5-3-26), `v8_sf_book2` −299 [−467, −186] (3-3-27). Both are below every Misty-belief bot with non-overlapping CIs.
- **verified (pooled, all rosters, 05:45 UTC):** `sf_leaf` −139 (16-1-29), `v8_sf` −158 (10-1-16), `v8_sf_book` −197 (8-0-18), `sf_top8` −286 (10-0-11), `deep_book` −462 (1-2-10), `sf_all` −563 (1-1-13).
- **verified (arena):** `sf_all` lost all three of its losses to unseen checks (ADR 0046).
- **verified (oracle suite):** this group scored 0.575 to 0.700, below `obscuro`'s 0.944.

## Consequences

The belief is the deciding part. Stockfish scoring helps only on top of Misty's exact belief (ADRs 0050, 0053).

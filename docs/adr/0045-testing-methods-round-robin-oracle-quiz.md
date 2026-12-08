# 0045. Judge candidates by a cross round-robin, the oracle attacker and the arena-loss quiz, not by score against v7

- **Status:** Proposed
- **Date:** 2026-12-08
- **Step:** experiment methodology
- **Decided by:** AJ (asked for head-to-head testing of all candidates); Claude Code (method details and this record)
- **Source:** `docs/results/2026-12-08-round-robin-cloud/`, `docs/results/2026-12-08-oracle-suite/`, `docs/results/2026-12-08-v7-review/`, ADR 0038 (oracle attacker), ADR 0031 (replay quiz), ADR 0030 (SPRT)

## Context

Through Dec 7 we ranked bots by local score against the previous bot. It failed twice: v6 (0.787 vs β 10) went 2-0-6 on the arena, and `sf_all` (0.95 vs v7) went 3-3, losing its 3 games the way v7 did. Every candidate beats v7, so "vs v7" no longer separates them.

## Decision

Rank candidates with three tests, in this order of weight:

1. **Cross round-robin.** Every candidate plays every other in both colors at 3+2 on 2 cores. Cloud shards (`run_rr2.py`) append results to `round-robin-dec8/s*.jsonl` in the project library. `report.py` gives a cross table, Wilson CIs, and Bradley-Terry Elo with a light prior and 200-sample bootstrap CIs. Rosters change as bots are added or dropped (`candidates.txt`), so the pooled table mixes rosters. Decisions use the current-roster table.
2. **Oracle suite** (Liam, ADR 0038). Each candidate plays the harness-only `oracle_attacker`, which sees the true board and plays forcing king attacks, 20 pairs in both colors on Azure (`scripts/azure_match.py --round-robin ... --vs oracle_attacker`). This is the closest local stand-in for the arena's king hunters.
3. **Replay quiz on real arena losses** (ADR 0031, window 10). A pre-screen only.

Plus the arena itself for each upload.

## Alternatives considered

- **Score vs v7 with SPRT (ADR 0030):** kept only as a smoke test.
- **Fixed 60-game pairings:** detect only scores above ~0.62; the round-robin pools information across opponents instead.

## Evidence

- **verified (oracle suite, Dec 7 23:34 to Dec 8 00:44 ET, Azure, 5 regions, 15 slots, source 8ee8ba0):** score vs `oracle_attacker`: `obscuro` 0.944 (36 games), `hybrid_all_sf` 0.700 (40), `sf_top8` 0.613 (40), `deep_book` 0.583 (36), `sf_all` 0.575 (40), v7 0.431 (36). 4 games each were lost to one killed shard and one registry error. `docs/results/2026-12-08-oracle-suite/scores.txt`.
- **verified (round-robin, current roster, 05:45 UTC Dec 8, 216 games, 0 failures):** `msf_clock` +126, `msf_king` +80, `msf_all` +54, `msf_deep` +46, `msf_mate` −24, `misty_sf` −47, `msf_repair` −69, `obscuro` −76, `msf_heavy` −91. CIs overlap except `msf_clock` above 0. `current-roster-0545utc.txt`.
- **verified (quiz):** on v7's 15 losses every candidate fixes 14 to 17 of 33 earlier blunders vs 10 for v7. None saves the 9 already-lost endings.
- **assumed:** the oracle score tracks the arena better than head-to-head. v6 and v7 both scored about 0.3 to 0.43 against it and both did badly on the arena, but we have no arena data yet for the oracle's top bot.
- **Disagreement to note:** `obscuro` leads the oracle suite by far but sits mid-table in the round-robin. Two reasons are possible: the round-robin used an older or slower `obscuro` build, or the msf bots exploit it specifically. **unverified**.

## Consequences

- An upload should lead or tie the round-robin's current roster and score at least 0.6 against the oracle.
- The round-robin table must be regenerated from raw shards (kept in `docs/results/2026-12-08-round-robin-cloud/raw/`) before each decision. The interim tables age quickly.

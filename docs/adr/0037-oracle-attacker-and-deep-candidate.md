# 0037. Add an oracle attacker and a "loses next turn" quiz score; propose `hybrid_all_deep` as the next arena candidate

- **Status:** Proposed
- **Date:** 2026-12-08
- **Step:** Hybrid (local testing)
- **Decided by:** Claude Code
- **Source:** `docs/log.md` § Local tests that punish v7's arena losses (2026-12-08); `docs/results/2026-12-08-local-testing/`; `docs/results/2026-12-07-v7-first-losses/`

## Context

Arena v7 (`hybrid_all`, ADR 0036) lost its first two games to HYPOTHERMIA. Each was decided one move before the king fell, by a move that let the opponent force a king capture. Our local tests miss this:

- The replay quiz (ADR 0031) flags only moves that lose the king right away or hang material. All three deciding moves passed both checks.
- Every local opponent is one of our own bots. None plays an aimed attack.

As a result, self-play rankings (v7 beat v6 0.711) didn't predict the arena, where both lost. The bot is due Dec 11, so there is time for one or two more uploads, and we need a local test that ranks candidates the way the arena does.

## Decision

1. **Add `oracle_attacker` as a harness-only opponent** (`harness/oracle_agent.py`). `harness.game.play_game` hands it the true board through a `see_true_board` hook. It never self-loses, plays a forcing king-capture move when one exists, and otherwise plays `hunter`'s choice on the true board. `harness/agents.py` merges it with `bot.agents.REGISTRY` for the harness CLI only. Nothing under `bot/` imports it, so invariant 1 (no leakage into `bot/`) holds.
2. **Add the `king2` ("loses next turn") score to the replay quiz,** with three new summary rows: lost-next-turn moves fixed/made, losing moves avoided without `king2`, and losses with a real escape.
3. **Use "score against `oracle_attacker`, paired on the same seeds" as the main local screen** for arena candidates, next to the quiz.
4. **Propose `hybrid_all_deep` as the next arena candidate,** subject to points 1 and 2 under Consequences.

## Alternatives considered

- **Keep ranking candidates head to head.** v7 beat v6 0.711 head to head but ties it against the oracle (+0.025 [−0.142, +0.183]), and both lost on the arena. Head to head rewards beating our own style.
- **Scripted fast-attack opening opponents** (suggested in the v7-first-losses README). Not built yet. They would complement the oracle, which doesn't open aggressively.
- **Give the oracle deeper forced-capture search.** One ply of forcing is the exact pattern of the v7 losses, and it already beats β 10 0.850. Deeper search would slow every match.

## Evidence

- **verified**: the oracle beats baseline 1.000, v1 0.960, `hunter` 0.930 and β 10 0.850 (50 pairs each, seed 0, console output only).
- **verified**: against the oracle (30 pairs per seed), v6 scored 0.300 (seed 0) and v7 0.338 [0.259, 0.426] over seeds 0 and 1. `hybrid_all_deep` scored **0.513 [0.424, 0.600]** over seeds 0 and 1.
- **verified**: paired deep − v7 = **+0.175 [+0.067, +0.279]** over 60 pairs (seeds 0 and 1). By seed: +0.150 [+0.000, +0.292] and +0.200 [+0.050, +0.350].
- **verified**: replay quiz over 51 arena losses (v3, v6, v7, seed 0). Deep vs v7: lost-next-turn moves fixed 6/14 vs 5/14; earlier moves made worse 4 vs 8; losses with a real escape 30/51 vs 28/51.
- **assumed** (from `bot/deep_worker.py`): every local deep run was single-process, because the helper starts only on POSIX.
- **unverified**: that the oracle score predicts arena results better than head to head. It agrees on v1, β 10, v6 and v7, but we have no arena data for deep.

## Consequences

- Candidates can now be screened against an opponent that punishes the arena's main loss pattern, in about 20–35 minutes per 60 games.
- Before uploading `hybrid_all_deep`:
  1. Run it on Linux/WSL, where its second-core helper is active, and check per-move time against the 180 s + 2 s clock.
  2. Build a diagnostics variant if we want stderr logs as for v7, and pass `scripts/check_package.sh`.
- Even deep fixes only 6 of 14 lost-next-turn moves in arena losses. Belief coverage of the attacker (v7-first-losses finding 2) remains the main open problem.
- The `see_true_board` hook is in the harness game loop only. It doesn't change the loop order, so harness–referee equivalence is unaffected (assumed; the equivalence test runs in the full suite).

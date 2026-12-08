# Local tests that punish v7's arena losses: oracle attacker and "loses next turn" quiz

v7's first two arena losses ([2026-12-07-v7-first-losses](../2026-12-07-v7-first-losses/README.md)) were each decided one move before the king fell, by a move that let the opponent force a king capture. Neither the replay quiz nor any of our local opponents could see that. This folder records the three tools built to fix that, and what they say about v6, v7 (`hybrid_all`) and `hybrid_all_deep` (ADR 0032).

**Machine:** Windows 11 dev laptop, 22 logical cores, Python 3.11 (`.venv`). Runs dated Dec 7–8, 2026 (the folder's date is when the work started).

## What was built

- **`oracle_attacker`** (`harness/oracle_agent.py`, harness-only, registered in `harness/agents.py`).
  - `harness.game.play_game` hands it the true board before each of its moves (the `see_true_board` hook).
  - It never leaves its own king capturable. It plays a move that **forces a king capture next turn** whenever one exists. Otherwise it plays `hunter`'s choice (the fitted arena feature model), scored on the true board.
  - It stands in for strong arena teams whose beliefs are good. `bot/` never imports it, so the leakage invariant (about `bot/`) holds.
- **A `king2` ("loses next turn") score in `harness/replay_quiz.py`.** A move gets `king2` when the king isn't capturable right away, but the opponent has a reply after which every move of ours loses the king. The quiz now also prints **lost-next-turn moves fixed / made**, **losing moves avoided, not lost next turn either**, and **losses with a real escape**.
- **`harness/arena_compact.py`** writes a team's arena replays as compact quiz game lines (`games/v3-games.txt`, `v6-games.txt`, `v7-games.txt`: 58, 8 and 2 games).
- **Tests:** `tests/test_local_testing.py` (8 tests) uses v7's two arena games, copied to `tests/fixtures/arena-v7/`. They have their own folder because existing tests count the games in `tests/fixtures/arena/`.
- **`harness/agents.py`** merges the harness-only agents with `bot.agents.REGISTRY`. `play_game` uses its `lookup()`, which reads the live bot registry, so tests that patch `bot.agents.REGISTRY` still work.

## Commands (repo root)

```sh
# compact game files (data/arena-neuman fetched with harness.arena_fetch_team)
for v in 3 6 7; do python -m harness.arena_compact data/arena-neuman --player <NeuMan id> --versions $v --out $R/games/v$v-games.txt; done

# oracle matches; v7 and deep ran side by side, 8 + 4 workers, for each seed
python -m harness.cli hybrid_all           oracle_attacker --pairs 30 --seed S --workers 8 --summary $R/oracle
python -m harness.cli hybrid_all_deep      oracle_attacker --pairs 30 --seed S --workers 4 --summary $R/oracle
python -m harness.cli hybrid_rerank_refill oracle_attacker --pairs 30 --seed 0 --workers 6 --summary $R/oracle

# paired comparisons (same seeds and pairs)
python -m harness.paired_compare $R/oracle/hybrid_all_vs_oracle_attacker_seed{0,1}.jsonl --vs $R/oracle/hybrid_all_deep_vs_oracle_attacker_seed{0,1}.jsonl

# replay quiz over all 51 arena losses of v3, v6 and v7
python -m harness.replay_quiz AGENT --games $R/games/v3-games.txt $R/games/v6-games.txt $R/games/v7-games.txt --seed 0 --workers 6 --out $R/quiz
```

`$R` is `docs/results/2026-12-08-local-testing`.

## Results

### Is the oracle strong? (verified, console output only, not saved)

`oracle_attacker` against our older bots, 50 pairs on seed 0 (100 games each):

| Opponent | Oracle's score [95% CI] |
|---|---|
| baseline | 1.000 [0.963, 1.000] |
| `particle_ev100` (v1) | 0.960 [0.902, 0.984] |
| `hunter` | 0.930 [0.863, 0.966] |
| `particle_ev100_prior10` (β 10) | 0.850 [0.767, 0.907] |

### Our bots against the oracle (verified, `oracle/`)

30 pairs per seed. The score is ours (win 1, draw ½).

| Agent | Seed 0 | Seed 1 | Both seeds (120 games) |
|---|---|---|---|
| v6 `hybrid_rerank_refill` | 0.300 [0.199, 0.425] | — | — |
| v7 `hybrid_all` | 0.325 [0.220, 0.451] | 0.350 [0.242, 0.476] | 0.338 [0.259, 0.426] |
| `hybrid_all_deep` | 0.475 [0.354, 0.599] | 0.550 [0.425, 0.669] | **0.513** [0.424, 0.600] |

Paired differences (`paired_*.txt`):

- **deep − v7: +0.175 [+0.067, +0.279], 60 pairs over both seeds.** By seed: +0.150 [+0.000, +0.292] on seed 0 and +0.200 [+0.050, +0.350] on seed 1.
- **v7 − v6: +0.025 [−0.142, +0.183], 30 pairs on seed 0.** That's no detectable difference, even though v7 beat v6 0.711 head to head.

### Replay quiz, 51 arena losses (verified, `quiz/`, seed 0)

| | v7 `hybrid_all` | `hybrid_all_deep` |
|---|---|---|
| Losing moves avoided | 32/51 | 32/51 |
| Losing moves avoided, not lost next turn either | 25/51 | 26/51 |
| Bad earlier moves fixed (hung 3+) | 24/49 | 26/49 |
| Earlier moves made worse | 8 | 4 |
| Lost-next-turn moves fixed | 5/14 | 6/14 |
| Made lost-next-turn | 5 | 4 |
| Losses with a real escape | 28/51 | 30/51 |

## Findings

1. **The oracle separates bots in a way our self-play didn't (verified).** v6 and v7 are tied against it (paired +0.025), and both lost on the arena, while head to head v7 beat v6 0.711. The oracle's ordering (v1 < β 10 < v6 ≈ v7 < deep) matches the arena's ordering better than head to head does. That last comparison is assumed, from the arena records: we haven't measured a correlation.
2. **`hybrid_all_deep` beats v7 against the oracle: +0.175 [+0.067, +0.279] over 60 pairs (verified).** It is the only variant to reach about 0.50. All of the gain is as Black: 0.550 and 0.617, against v7's 0.250 and 0.217. As White, both scored exactly 0.400 (seed 0) and 0.483 (seed 1).
3. **On the quiz, deep is at most slightly better (verified).** The quiz's own limits apply: after a divergence it still feeds the real game. Fewer earlier moves were made worse (4 vs 8), and the other rows differ by 1 or 2 out of 51, which is within noise.
4. **Even the best variant fixes only 6 of the 14 lost-next-turn moves in arena losses (verified).** The forced king capture that decided v7's losses is still mostly unsolved.

## Caveats

- **The deep search ran single-process in every Windows run here (assumed, from code).** `bot/deep_worker.py` starts its second-core helper only when `os.name == "posix"`. On the Linux arena it would use two processes. The arena configuration was not measured locally.
- **The oracle is one opponent style:** a one-ply forced-capture finder plus `hunter`. It doesn't scout, open with fast attacks, or adapt.
- **Clocks are wall time.** The first seed-1 attempt (Dec 7, 7:35 pm) overlapped a laptop standby from 7:38 to 9:02 pm, and the time guard fired in 8 games. That attempt was killed and rerun with the machine kept awake (seed-1 stderr in `*_seed1.stderr`, 0 time guards). Its partial games are not saved, but its stderr lines are appended to the end of `hybrid_all.stderr` and `hybrid_all_deep.stderr`. The seed-0 runs ended before the standby, and their results have no time guards.
- v6 was run on seed 0 only.

## Used by

- [ADR 0037](../../adr/0037-oracle-attacker-and-deep-candidate.md)
- [`docs/log.md` § Local tests that punish v7's arena losses](../../log.md#local-tests-that-punish-v7s-arena-losses-2026-12-08)

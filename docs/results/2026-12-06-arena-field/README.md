# Misty against the 6.7980 arena field, December 6, 2026

The public match history contained 822 rated games for NeuMan v1 against 55 opponents, covering November 29 through December 6 (Eastern time). Its record was 178 wins, 10 draws and 634 losses, matching the leaderboard's active-version record. The rating was 1023.46. The deployed code was `particle_ev100`. [Leaderboard snapshot](leaderboard.json) · [Match history](matches.json) · [v1 provenance](../2026-11-29-arena-first-30/README.md)

## Full games

We ran `misty_clock` against the local course baseline and the code used for NeuMan v1. Each opponent played 12 color-swapped pairs, seed 31, with the standard 1,000-ply cap and simulated 180+2 clock. The local harness supplies clock readings and records think time. Official arena results for Misty would require an active Misty submission.

| Opponent | Local match output | Official NeuMan v1 record against opponent, W–D–L |
|---|---|---|
| Course baseline | 20–1–3, 85.4% score. [Local result](baseline.txt) | 55–1–12 |
| NeuMan v1 | 12–3–9, 56.3% score. [Local result](v1.txt) | — |

## Recorded student matchups

We selected the latest three king-capturable games per color where available against three current opponent versions. Both colors are represented for every team. We ran Misty on each historical NeuMan turn using the recorded observations, clocks and prior own moves. A full-board referee then checked whether the proposed move immediately lost by king exposure and whether any safe legal move existed. All 336 proposals were legal. Each subsequent probe starts from the recorded continuation. These data measure immediate king safety on positions v1 reached. Game outcomes after Misty deviates are unknown.

| Opponent | Official v1 W–D–L across versions | Replays | Decisions with a safe move | v1 avoidable losses | Misty avoidable losses |
|---|---:|---:|---:|---:|---:|
| Knight Vision v37 | 0–0–2 | 2 | 33 | 1 | 1 |
| In Pawn Sight v14 | 0–0–16 | 6 | 142 | 3 | 7 |
| 441A v2 | 5–2–33 | 6 | 156 | 4 | 5 |

**Verified.** In the 331 decisions with a safe move, Misty avoided four v1 losses and introduced nine. All nine occurred after the opening and every attacking piece in those nine positions was hidden at the time of the choice. For example, playing Black against In Pawn Sight, Misty proposed moving its queen from d8 to a5. White's hidden queen on f7 could then take the king. NeuMan's actual bishop move from f8 to e7 was safe for that turn. [Replay](https://6s890.lids.mit.edu/api/games/q4gq23ym) · [All decisions](decisions.json) · [Sample manifest](sample.json)

**Interpretation.** The largest observed safety deficit was against In Pawn Sight. Six replays share one historical policy and contain correlated turns. They support testing hidden-attacker defenses, while a projected win rate against that team remains unverified.

## Reproduction

Apple M5 Pro, Python 3.12.1. From the repository root, the following commands rerun the frozen sample and both local matches. The evaluator downloads any missing sample replay from the public API. Wall-time search can choose different moves under different CPU loads. The original choices are in the stored decision rows. The script's `fetch` mode takes a new snapshot of the live leaderboard and latest games.

```bash
p=docs/results/2026-12-06-arena-field
PYTHONPATH=. python3 "$p/evaluate.py" evaluate
python3 -m harness.cli misty_clock baseline --pairs 12 --seed 31 --workers 3 --summary "$p"
python3 -m harness.cli misty_clock particle_ev100 --pairs 12 --seed 31 --workers 3 --max-plies 1000 --summary "$p"
```

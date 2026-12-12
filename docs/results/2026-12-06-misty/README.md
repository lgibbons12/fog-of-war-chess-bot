# Misty experiment, December 6, 2026

The prototype adapts [Misty's](https://github.com/brianhliou/misty) observation-consistent successor enumeration and one-sided growing-tree PCFR+ to the course referee. Its belief set is exact until the 256-world or wall-time limit truncates it. The tree shares strategies across hypothetical positions that produce the same information at a decision. It uses an in-process material value at its frontier and can search up to eight sampled worlds. This port uses the Python solver and leaves out Misty's Rust extension, Stockfish leaf analysis, knowledge-distance pruning and resolve gadget.

The clock budget spends an increment fraction plus a fraction of the bank, with a smaller cap in quiet opening positions. The nominal cap is 2.4 seconds. Belief updates use part of that same budget. The agent can always return an observation-legal fallback when belief is empty or the first complete search pass cannot finish. If the retained belief runs empty, the fallback handles the rest of that game.

## Local play

**Verified** on an Apple M5 Pro running Python 3.12.1. Each variant played 12 games against the current `particle_ev100` agent, in six color-swapped pairs. The `misty_fixed` variant has a 0.20-second fixed budget and scouting disabled. `misty_core` has adaptive time and scouting disabled. `misty` adds the pooled scouting profile to adaptive time.

| Variant | W–D–L | Score with 95% interval | Median completed depth | Median expansions |
| --- | ---: | ---: | ---: | ---: |
| `misty_fixed` | 9–1–2 | 0.792 [0.509, 0.933] | 5 plies | 93 |
| `misty_core` | 7–3–2 | 0.708 [0.428, 0.887] | 6 plies | 240 |
| `misty` | 3–3–6 | 0.375 [0.165, 0.646] | 6 plies | 240 |

Depth is the deepest line visited in a completed pass. It and expansions are medians over turns that completed at least one ply, respectively 259/392, 201/386 and 266/476 decisions. The variants visit different positions over the course of a game. The match intervals are from the existing harness, and the variants were run with the same pair seeds. Wall-clock searches can complete different numbers of expansions when machine load changes.

**Verified** belief coverage on a separate sample of 192 replayed decisions from eight public games was 116/192. Coverage was 60/64 in the first eight plies and 23/64 in plies 16–23. Four decisions had an empty belief set. The median update was 14 ms and the maximum was 451 ms with the test's time budget. See [belief coverage](belief-coverage.jsonl) and [match telemetry](match-telemetry.csv).

**Unverified** whether the additional search improves arena Elo. In these local games, the fixed variant scored highest despite searching fewer nodes on turns with a functioning belief. The scouting variant's lower score provides a reason to test weaker prior blends and stronger belief coverage before promoting it.

**Verified** 97 tests passed. The final ZIP won both local referee validation games against the starter baseline, one in each color, under 180+2. The referee also completed a separate 1+0.025 game to its 100-ply cap without a time forfeit. [Test output](tests.txt) · [Package check](package-check.txt)

## Opponent scouting

**Verified** 113 distinct completed public games, comprising 60 field games, 30 Troup games and 30 smusebots games before deduplication. The profile fit on 89 games and held out 24 in a chronological split that always reserves NeuMan games. The sample includes 3 visibly unsafe moves in 989 mixed-safety choices. There were 103 king exposures that the mover could not establish from its current view, and 75 had a truly safe alternative. Troup v8 accounted for 9 avoidable exposures in its 30 targeted games and smusebots v12 for 13 in its 30 targeted games.

The runtime profile estimates visible king-safety choices and visibly profitable captures. It conditions the capture estimate on visibly safe alternatives and shrinks each upload version's estimate toward the pooled rate by 24 equivalent decisions. On 475 held-out capture decisions, Brier score was 0.365 with uniform legal moves, 0.244 with the pooled model, and 0.244 with version-specific estimates. The game-bootstrap 95% interval for team-version minus pooled Brier was [−0.0072, 0.0104]. Of 237 held-out mixed-safety choices, all were visibly safe. See [scouting output](scout-output.txt) and [game IDs and diagnostics](scout-report.json).

The packaged bot uses pooled estimates for anonymous matches. For a known pre-match opponent, the local command accepts a team ID and upload version. Search mixes the profile into hypothetical opponent decisions with 20% weight. The weights use the opponent's hypothetical view and its legal replies. This test measured reply prediction on completed games and win rate in a local harness.

## Reproduction

Run the commands from the repository root. The [arena API](https://www.mit.edu/~6.7980/fow/api.html) provides public completed games. Download the three samples sequentially. The report records the IDs needed to reproduce the original sample after the newest-game cursor advances.

```bash
python3 -m transformer_bot.download_replays --count 60 --pages 2 --output data/misty-scout
python3 -m harness.arena_fetch_team --player a2efcbf39ccaa8c7edbe6afd5aac46fc --out data/misty-troup --limit 30
python3 -m harness.arena_fetch_team --player c1cfe8e1ef186f35f02fcb2e3730f6b1 --out data/misty-smusebots --limit 30

results=docs/results/2026-12-06-misty
python3 -m harness.scout_opponents --data data/misty-scout --data data/misty-troup --data data/misty-smusebots \
  --out bot/misty_scout.json --report "$results/scout-report.json" > "$results/scout-output.txt"
PYTHONPATH=. python3 "$results/measure_belief.py" data/misty-scout > "$results/belief-coverage.jsonl"

for variant in fixed core scout; do
  agent="misty_$variant"
  if [ "$variant" = scout ]; then agent=misty; fi
  python3 -m harness.cli "$agent" particle_ev100 --pairs 2 --seed 0 --workers 2 --max-plies 180 \
    --save-replays "replays/misty-$variant-gate" --summary "$results" > "$results/$variant-vs-particle.txt"
  python3 -m harness.cli "$agent" particle_ev100 --pairs 4 --seed 1 --workers 3 --max-plies 180 \
    --save-replays "replays/misty-$variant-gate" --summary "$results" > "$results/$variant-vs-particle-seed1.txt"
done
python3 "$results/match_telemetry.py" > "$results/match-telemetry.csv"

python3 -m pytest tests test_uniform_random.py
PYTHON=python3 bash scripts/package.sh misty
PYTHON="$(command -v python3)" bash scripts/check_package.sh
python3 referee.py --trusted-local --white 'python3 -u -m bot.protocol --agent misty --seed 2' \
  --black 'python3 baseline.py --seed 1' --base-time 1 --increment 0.025 --max-plies 100 \
  --output replays/misty-short-clock.json
```

See [the decision record](../../adr/0025-misty-core-experiment.md) and [project log](../../log.md#misty-core-experiment-2026-12-06).

# Misty coverage and depth tuning, December 6, 2026

Both passes share the `misty_fixed` control and its nominal 200 ms turn budget. The pooled scout blend is disabled in all four variants to isolate belief and search. Experiments ran on an Apple M5 Pro with Python 3.12.1 and chess 1.11.2.

- `misty_coverage` gives belief updates up to 130 ms of the same turn budget, compared with 70 ms in the control. It uses visible piece changes to reject impossible transitions early, keeps one reachable history per position and halfmove clock, and retains a reserve of up to another 256 distinct worlds. The existing arena-fitted move features softly favor plausible histories when the cap binds. Different repetition histories for the same position can be discarded by this coalescing.
- `misty_deep` keeps the control's belief updater and eight-world search cap. It reuses the referee's repetition key, batches tree growth between equilibrium passes, and evaluates second opponent replies for promising root moves before spending more time on longer lines.
- `misty_combined` uses both changes. Search receives the part of the 200 ms turn budget that remains after belief updates.

## Coverage on public replays

**Verified** on the first 24 plies of 12 cached games held out from the scouting fit. One game ended earlier, leaving 281 positions. Every variant received the same observed boards and recorded own moves. The truth check ran only in the benchmark. There were zero illegal selections and zero disagreements with the referee's legal move sets.

| Variant | True position retained | True position sampled for search | Empty belief |
| --- | ---: | ---: | ---: |
| Fixed control | 178/281 | 89/281 | 19/281 |
| Coverage first | 217/281 | 104/281 | 6/281 |
| Depth first | 179/281 | 96/281 | 17/281 |
| Combined | 220/281 | 103/281 | 8/281 |

Coverage-first improved full belief coverage by 13.9 percentage points, with a 95% bootstrap interval of +6.8 to +22.2 points over games. Two games also appeared in the tuning smoke sample. Excluding them, the fixed control retained 145/233 positions, coverage-first retained 176/233, and combined retained 180/233. No reserve-only recovery occurred in the main replay run. A regression fixture exercises recovery when the active set loses the true position and the reserve retains it. [Replay summary and raw outputs](main/summary.json)

The eight-game smoke test retained 118/192 true positions with the control at 70 ms, 131/192 with coverage-first at 70 ms, and 148/192 with coverage-first at 130 ms. Empty beliefs numbered 14, 4 and 2 respectively. The equal-slice comparison tests the coverage changes together. The longer slice tests the effect of reallocating time within the turn. [Control](belief-smoke-control-70ms.jsonl) · [Coverage at 70 ms](belief-smoke-coverage-70ms.jsonl) · [Coverage at 130 ms](belief-smoke-coverage-130ms.jsonl)

## Search at equal time

**Verified** on 12 shared snapshots. Both modes searched exactly the same ordered hypothetical worlds and legal root moves from the same RNG state, with a 130 ms search deadline each.

| Median per position | Fixed control search | Depth-first search |
| --- | ---: | ---: |
| Deepest ply in a completed pass | 3.5 | 5 |
| Tree expansions | 47.5 | 75 |
| Root moves reaching a first opponent reply | 23.5 | 15 |
| Root moves reaching our next move | 2 | 10.5 |
| Root moves reaching a second opponent reply | 0.5 | 7.5 |
| Search time | 130.8 ms | 131.2 ms |

Depth-first reached a deeper completed line on 10 of 12 snapshots. Its policy spends time on more continuations under fewer initial moves. In the end-to-end 200 ms replay, median completed depth was 4 for the control and 5 for both the depth-first and combined variants. Median total decision times were 201–202 ms across the four variants. The largest replay turn took 217 ms. The local match maximum was 225 ms. [Fixed position measurements](main/fixed.jsonl)

## Local matches

**Verified** 32 color-balanced games per opponent and variant. Every configuration used eight pairs on each of seeds 2 and 3. A score is wins plus half the draws, divided by games. The paired intervals below bootstrap the shared seeds and color-swapped pairs.

| Variant | vs. `particle_ev100` | W–D–L | vs. `hunter` | W–D–L |
| --- | ---: | ---: | ---: | ---: |
| Fixed control | 43.8% | 11–6–15 | 60.9% | 17–5–10 |
| Coverage first | 65.6% | 17–8–7 | 65.6% | 21–0–11 |
| Depth first | 54.7% | 16–3–13 | 43.8% | 13–2–17 |
| Combined | 81.2% | 23–6–3 | 75.0% | 23–2–7 |

The combined candidate gained 37.5 points over the fixed control against `particle_ev100`, with a 95% paired interval of +17.2 to +57.8 points. Against `hunter`, it gained 14.1 points with an interval of −10.9 to +39.1. The depth-only candidate's higher search depth did not carry over to a higher score against `hunter`. The combined candidate is the lead for further arena testing. This is local match evidence and the candidate has no live arena record. [All paired intervals](paired-matches.txt)

A fresh direct comparison on seed 4 gave the combined agent a 47.9% score, with 10 wins, 3 draws and 11 losses against the fixed control. The 95% interval was 29.6–66.8%. [Direct comparison](confirmation.txt)

A separate 16-game replication against `particle_ev100` on seed 5 scored 81.2% for combined and 68.8% for fixed. The paired gain was +12.5 points with a 95% interval of −3.1 to +28.1. [Combined replication](combined-particle-replication.txt) · [Fixed replication](fixed-particle-replication.txt)

Each of the three packages completed a 180+2 local referee game in each color against the starter baseline. A separate 1.5+0.025-second match between the combined and depth-first variants completed by king capture, with both clocks above zero. [Coverage package check](package-coverage.txt) · [Depth package check](package-deep.txt) · [Combined package check](package-combined.txt) · [Short-clock check](short-clock.txt)

The full suite passed 98 tests. A subsequent focused run passed all 17 tests, including the final fixed-expansion depth regression. [Full suite](tests.txt) · [Focused tests](tests-focused.txt)

## Reproduction

Run from the repository root with the cached replays used in the [original experiment](../2026-12-06-misty/README.md#reproduction). The clock-based results can vary with machine load.

```bash
misty_tuning_results=docs/results/2026-12-06-misty-tuning
PYTHONPATH=. python3 docs/results/2026-12-06-misty/measure_belief.py data/misty-scout \
  --belief-seconds 0.070 > "$misty_tuning_results/belief-smoke-control-70ms.jsonl"
PYTHONPATH=. python3 docs/results/2026-12-06-misty/measure_belief.py data/misty-scout \
  --coverage --belief-seconds 0.070 > "$misty_tuning_results/belief-smoke-coverage-70ms.jsonl"
PYTHONPATH=. python3 docs/results/2026-12-06-misty/measure_belief.py data/misty-scout \
  --coverage --belief-seconds 0.130 > "$misty_tuning_results/belief-smoke-coverage-130ms.jsonl"

python3 -m harness.misty_compare --report docs/results/2026-12-06-misty/scout-report.json \
  --data data/misty-scout --data data/misty-troup --data data/misty-smusebots \
  --out "$misty_tuning_results/main" --game-offset 3 --games 12 --plies 24 \
  --fixed-positions 12 --workers 4 > "$misty_tuning_results/main/run.txt"

for misty_variant in fixed coverage deep combined; do
  for misty_opponent in particle hunter; do
    bash "$misty_tuning_results/run-matches.sh" "$misty_variant" "$misty_opponent"
  done
done
python3 -m harness.cli misty_combined misty_fixed --pairs 12 --seed 4 --workers 6 --max-plies 180 \
  --save-replays replays/misty-tuning/confirmation --summary "$misty_tuning_results" > "$misty_tuning_results/confirmation.txt"
for misty_variant in fixed combined; do
  python3 -m harness.cli "misty_$misty_variant" particle_ev100 --pairs 8 --seed 5 --workers 4 --max-plies 180 \
    --summary "$misty_tuning_results" > "$misty_tuning_results/$misty_variant-particle-replication.txt"
done

for misty_variant in coverage deep combined; do
  PYTHON=python3 bash scripts/package.sh "misty_$misty_variant" "dist/misty-$misty_variant.zip"
  PYTHON="$(command -v python3)" bash scripts/check_package.sh "dist/misty-$misty_variant.zip" \
    > "$misty_tuning_results/package-$misty_variant.txt"
done
python3 -u referee.py --trusted-local --white 'python3 -u -m bot.protocol --agent misty_combined --seed 7' \
  --black 'python3 -u -m bot.protocol --agent misty_deep --seed 7' --base-time 1.5 --increment 0.025 \
  --max-plies 120 --output replays/misty-tuning/short-clock.json
python3 -m pytest tests test_uniform_random.py
python3 -m pytest tests/test_misty_agent.py tests/test_misty_belief.py tests/test_misty_search.py tests/test_leakage.py
```

See [ADR 0026](../../adr/0026-misty-coverage-depth.md) and the [project log](../../log.md#misty-coverage-and-depth-tuning-2026-12-06).

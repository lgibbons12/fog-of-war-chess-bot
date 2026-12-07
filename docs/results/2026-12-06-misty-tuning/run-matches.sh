#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../../.."

misty_results=docs/results/2026-12-06-misty-tuning
misty_variant="${1:?Pass fixed, coverage, deep or combined}"
misty_opponent="${2:?Pass particle or hunter}"
misty_enemy="$misty_opponent"
if [ "$misty_opponent" = particle ]; then misty_enemy=particle_ev100; fi

python3 -m harness.cli "misty_$misty_variant" "$misty_enemy" \
  --pairs 8 --seed 2 3 --workers 4 --max-plies 180 \
  --save-replays "replays/misty-tuning/$misty_variant-$misty_opponent" \
  --summary "$misty_results" > "$misty_results/$misty_variant-$misty_opponent.txt"

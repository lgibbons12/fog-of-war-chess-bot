#!/usr/bin/env bash
# Step 4 Part F gate for the starter v2 weights (particle_ev100_features), 200 pairs x seeds 0-2.
# Item 2: head to head vs v1. Item 3: v1 and v2 each vs hunter and vs particle_ev100_capture.
# Usage (repo root): bash docs/results/2026-12-05-v2-starter-gate/run.sh [python] [workers]
set -euo pipefail
PY=${1:-.venv/Scripts/python.exe}
WORKERS=${2:-20}
OUT=docs/results/2026-12-05-v2-starter-gate
run() {  # run A B name
  "$PY" -m harness.cli "$1" "$2" --pairs 200 --seed 0 1 2 --workers "$WORKERS" \
    --save-replays "replays/v2gate/$3" --summary "$OUT/summaries" > "$OUT/cli_$3.txt" 2> "$OUT/stderr_$3.txt"
}
[ -n "${SKIP_H2H:-}${LAMBDA:-}" ] || run particle_ev100_features particle_ev100 features_vs_v1
[ -n "${LAMBDA:-}" ] || for opp in hunter particle_ev100_capture; do
  run particle_ev100 "$opp" "v1_vs_$opp"
  run particle_ev100_features "$opp" "features_vs_$opp"
done
# Exploratory (run separately with LAMBDA=1): larger risk penalty with the fitted model.
if [ -n "${LAMBDA:-}" ]; then
  for lam in 300 1000; do
    for opp in hunter particle_ev100_capture; do run "particle_ev${lam}_features" "$opp" "ev${lam}_features_vs_$opp"; done
  done
fi

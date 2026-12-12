#!/bin/bash
# Copy the bind-mounted repo (/repo) to container-local /work, skipping heavy dirs.
# Windows bind mounts are slow; Python imports and Stockfish load from /work instead.
set -euo pipefail
mkdir -p /work/engines
tar -C /repo --exclude=./.git --exclude=./engines --exclude=./replays --exclude=./human-reading \
    --exclude=./moe_bot --exclude=./transformer_bot --exclude=./verification --exclude='*/__pycache__' -cf - . | tar -C /work -xf -
ln -sf /opt/sf/stockfish-linux /work/engines/stockfish-linux

# Obscuro (upstream Misty) vs v7, first results (Dec 8, 2026, ~03:40 UTC, partial)

**Agent:** `obscuro` (`bot/agents/obscuro_agent.py`, ADR 0042): upstream Misty v1.6 profile, Rust exact beliefs,
2-KLUSS + one-sided GT-CFR, Stockfish 19 leaves, arena time settings (`ARENA_ENV`).
**Opponent:** `hybrid_all` (arena v7).

## Commands

Machine: AJ's laptop, Docker Desktop (12 vCPU, 16 GB), image `python:3.14-slim` + chess 1.11.2 + numpy 2.3.5,
Stockfish 19 linux x86-64 universal. The repo is copied into the container (`scripts/docker_sync.sh`).

    python -m harness.cli obscuro hybrid_all --pairs 20 --seed 11 --workers 5 --save-replays out/b1 --summary out/b1
    python referee.py --trusted-local --white 'python -u -m bot.protocol --agent obscuro --seed 3' \
        --black 'python -u -m bot.protocol --agent hybrid_all_diag --seed 4' --max-plies 1000   # container --cpus=2

## Findings

- **verified (partial):** after 17 of 40 harness games, `obscuro` scored **16.5 / 17 (0.97)**: 16 wins by king
  capture in both colors, 1 threefold draw from a won position (upstream Misty issue #9; the known-position
  Stockfish override added after this run targets it). Per-game rows: `games_partial.csv`. With 17 games the
  95% interval is still wide (roughly 0.80 to 1.0), but the gap to v7 is large.
- **verified:** one full referee game (real clock, 2 CPUs) as White vs `hybrid_all_diag`: won by king capture in
  106 plies, 53 moves, mean 4.1 s per move, clock never below 65 s. Diagnostics: `referee_game_white.txt`.
- **verified, open issue:** move-time outliers. One referee move took 24.0 s (ply 58, |P| = 6,866) and harness
  moves under 5-way CPU contention reached 12 s. Misty's search cap is 2.5 s, so something else inside
  `pick_move` is unbounded at large |P|. Being profiled next; a 24 s move is survivable at 135 s on the clock
  but not late in a game.
- **verified, open issue:** `scripts/check_package.sh` on `dist/obscuro.zip` failed with "Bot startup timed out"
  on a busy machine (cold imports without `.pyc`). The zip's `build.sh` precompiles the bot; the check script
  does not run `build.sh`. Being investigated.

## Status

The harness match is still running; this folder will be updated with the full 40 games.

# Obscuro (upstream Misty) vs v7 (Dec 8, 2026)

**Agent:** `obscuro` (`bot/agents/obscuro_agent.py`, ADR 0042): upstream Misty v1.6 profile, Rust exact beliefs,
2-KLUSS + one-sided GT-CFR, Stockfish 19 leaves, arena time settings (`ARENA_ENV`).
**Opponent:** `hybrid_all` (arena v7; `hybrid_all_diag` in referee games).

## Commands

Machine: AJ's laptop, Docker Desktop (12 vCPU, 16 GB), image `python:3.14-slim` + chess 1.11.2 + numpy 2.3.5,
Stockfish 19 linux x86-64 universal. The repo is copied into the container (`scripts/docker_sync.sh`).

    python -m harness.cli obscuro hybrid_all --pairs 20 --seed 11 --workers 5 --save-replays out/b1 --summary out/b1
    # referee games, container limited to --cpus=2, colors alternating, 6 games:
    python referee.py --trusted-local --white 'python -u -m bot.protocol --agent obscuro --seed N' \
        --black 'python -u -m bot.protocol --agent hybrid_all_diag --seed M' --max-plies 1000

## Findings

- **verified:** harness match, 38 of 40 games finished (the last two hung inside the harness worker pool and were
  killed after an hour; not a bot fault as far as we can tell, **unverified**). `obscuro` scored
  **37 / 38 = 0.974**: 36 wins by king capture in both colors, 2 threefold draws from won positions (upstream
  Misty issue #9, played before the known-position Stockfish override). Rows: `games.csv`.
- **verified:** move times in the harness match under 5-way CPU contention on 12 vCPUs, 1,254 moves: mean 4.44 s,
  median 4.18 s, p95 7.79 s, max 22.7 s. Lowest clock reached: 24.2 s.
- **verified:** referee games with a real clock on 2 CPUs: **6 / 6 wins** (3 as White, 3 as Black) by king
  capture in 17 to 91 plies. Max move 10.4 s, lowest clock 52.3 s. Rows: `referee_games.csv`. Plus one earlier
  106-ply win as White (`referee_game_white.txt`).
- **verified:** after the first runs, Misty's material guards (`_catastrophe_prune`, `_commit_material_check`)
  were capped at 96 worlds in `ARENA_ENV`. They are pure Python and were the main source of 10 to 24 s moves.
  A clock-aware step (`_adapt_to_clock`) now shrinks the search cap below 80 s and 25 s left.
- **verified:** a slow-move profile (stack sampler) splits the remaining time between Stockfish leaf round
  trips and the pure-Python guards. Both are the targets of the Rust / two-core work.

## Caveats

The harness games ran 5 at a time on a shared laptop, so absolute move times are pessimistic. The referee sample
is 6 games. Both samples are against v7 only.

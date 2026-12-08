# 0037. Run upstream Misty (Obscuro reimplementation) as the `obscuro` agent, with its Rust core and a bundled Stockfish

- **Status:** Proposed
- **Date:** 2026-12-08
- **Step:** Obscuro line (experimental, no step spec)
- **Decided by:** Claude Code (direction requested by AJ: "rebuild the entire Obscuro build")
- **Source:** branch `obscuro-dec7`; assessment doc (Dec 7) and research doc

## Context

The arena line (v7, ADR 0036) uses JJ's ~700-line Python port of Misty: beliefs capped at 256 boards, a
material-only leaf, and ~40 post-search filters. The Dec 7 assessment traced the losses to the belief cap and
the weak leaf. Upstream Misty (Brian Liou, GPL-3.0-or-later, revision `db06fc7`) is a ~25k-line reimplementation
of Obscuro (Zhang & Sandholm): exact belief enumeration in Rust (uncapped by default), 2-KLUSS subgames,
one-sided GT-CFR with PCFR+, a resolve gadget, purification, Stockfish leaves, plus post-search catastrophe
guards tuned on live games. The arena gives Linux amd64, Python 3.14.8, 2 cores, 4 GiB, a 5-minute offline build.

## Decision

1. Vendor upstream Misty's `fow_chess` package unchanged under `bot/vendor/fow_chess`.
2. Build its Rust extension (`fow_rust`, PyO3) once as an **abi3 manylinux_2_28 wheel** (Rust 1.88, maturin 1.13,
   `--features pyo3/abi3-py311`) and commit the 2.3 MB `bot/vendor/fow_rust/fow_rust.abi3.so`. No compile at
   arena build time.
3. Bundle the official **Stockfish 19** Linux x86-64 universal binary (`engines/stockfish-linux`, 103 MB,
   GPLv3; gitignored, added by packaging) and point Misty at it via `FOW_STOCKFISH`.
4. `bot/agents/obscuro_agent.py` translates 64-character observations into Misty `Observation`s
   (own-capture square = lowest vanished own square, as Misty's own code does; capture landing square only
   when en passant cannot explain the loss), feeds every post-ply view, and plays `pick_move` with our clock.
   A visible king capture is always played; on any Misty exception it falls back to an observation-only move.
5. Arena time settings (`ARENA_ENV`): search hard cap 2.5 s, 45 moves to go, 10 s reserve, and the
   post-search guards sample 96 worlds (Misty default 1000). Below 25 s on the clock: cap 0.6 s, 24 worlds.

## Alternatives considered

- **Write our own Rust/C++ enumerator and search:** 25–45 h by the assessment's estimate; upstream already exists.
- **Compile Rust at arena build time:** needs cargo plus crates offline; a prebuilt abi3 `.so` avoids that.
- **Stockfish from source at build time:** 1–3 min of a 5-minute build limit; the prebuilt binary is simpler.

## Evidence

- **verified:** Misty's `visible_squares` equals the referee's `observation()` mask on 67,704 positions from
  300 random games (Docker, python:3.14-slim, chess 1.11.2).
- **verified:** `tests/test_obscuro_observation.py`: the agent's string-derived Observation equals Misty's
  transition-derived one (mask, pieces, own capture; landing never contradicts) over 40 random games.
- **verified:** startup to `ready` 2.6 s; first referee game vs `baseline.py` won (24 plies).
- **verified:** with Misty defaults moves took 5–21 s on 2 cores (profile: `_catastrophe_prune` 45 s and
  `_commit_material_check` 30 s of 117 s over 9 moves, pure Python over 1000 worlds); with `ARENA_ENV`
  2.5–3.4 s per move over 12 moves.
- Head-to-head vs v7: see `docs/results/2026-12-08-obscuro-vs-v7/` (pending).

## Consequences

The submission grows to ~85 MB compressed (Stockfish). The bot now spends belief time inside observe (not
budgeted by Misty's time manager); late-game belief explosions are the main timing risk to watch.

# 0041. Score the GT-CFR search's leaves with Stockfish instead of material

- **Status:** Proposed
- **Date:** 2026-12-08
- **Step:** Hybrid (Dec 7 Stockfish experiments)
- **Decided by:** Claude Code (experiment requested by AJ)
- **Source:** [`docs/results/2026-12-07-stockfish-leaf/`](../results/2026-12-07-stockfish-leaf/README.md), branch `sf-leaf-dec7`

## Context

v7 (`hybrid_all_diag`) chooses moves with a Python port of Misty's growing-tree PCFR+ search. Every new
node gets a leaf value of `tanh(material/500)`. Material can't see a piece that is about to be lost, so the
search misjudges any leaf with a capture pending. Upstream Misty uses Stockfish leaves with the same tanh
scale. The arena allows bundled binaries (Linux amd64, 2 cores, 4 GiB, 15 s init, 180 s + 2 s clock).
Another thread had already fetched Stockfish 19.

## Decision

Add an optional batch leaf evaluator to `bot/misty_search.search` (`leaf_eval`, `leaf_max_depth`). The
default (`None`) keeps the old behavior exactly, and the evaluator draws no randomness. `bot/stockfish_leaf.py`
provides one:

- `go depth 1` on the full hypothetical board, one thread, 16 MB hash. Side-to-move centipawns map to our
  side's `tanh(cp/500)`, clamped to ±0.99 so leaves never equal the exact ±1.0 terminals that the
  sampled-loss penalty counts.
- King capture: `referee.outcome` runs first. A position where the side to move can take the king is a
  terminal and never reaches the engine, so a sent position never has the side not to move in check.
- `bestmove (none)` (checkmate or stalemate) scores as lost for the side to move. Here stalemate is a loss,
  not a draw.
- Positions that could crash the engine (a pawn on rank 1 or 8, not exactly one king a side, more than two
  checkers, side not to move in check) get the material value.
- One shared engine per process, pipelined batches (one per expansion), and an LRU cache by FEN. On any
  engine exception the search finishes on material values and the agent drops the engine for the rest of
  the game.
- Registry: `hybrid_all_sf` (all depths), `hybrid_all_sf_d2` (engine within 2 plies, material deeper),
  `hybrid_all_sf_e2` (two engines per batch), `hybrid_all_sf_diag`.
- `scripts/package.sh` bundles the Linux binary for agents with an `sf` part in their name.

## Alternatives considered

- **Static `eval` command:** about 3× slower per call than `go depth 1` because of its verbose output, and
  it has no quiescence.
- **A different tanh scale:** SF 19's normalized cp makes a queen about 500, so the same 500 scale is
  gentler than material was. We kept 500 to match upstream Misty. The margins in the hybrid rerank
  (0.2 / 0.5) weren't retuned.
- **Scoring root moves with Stockfish on sampled boards instead (StrangeFish-style):** that is the
  separate `sf_all` / `sf_top8` thread, not this one.

## Evidence

- **Verified:** unit tests in `tests/test_stockfish_leaf.py` cover sign and side, stalemate and mate as losses, unsafe-board fallback, batch order and duplicates, a hanging queen seen beyond material, and the search hook (counting, depth limit, failure fallback).
- **Verified (60 games, seed 0, local 2-core Docker):** `hybrid_all_sf` vs `hybrid_all` scored 0.633 (W36 D4 L20), with a 95% Wilson CI of [0.507, 0.744] and a pair-level 0.633 ± 0.119. The interim 15-game figure (0.767) overstated it. These games predate the piece-count fix, and 3 of them lost the engine partway through.
- **Verified:** about 3 expansions a move instead of about 12 at the same budget. One `go depth 1` costs about 0.6–1 ms idle.
- **Verified:** Stockfish 19 exits on piece counts no promotion can reach ("Too many pieces"). `engine_safe` now rejects them, and a dead engine restarts up to 3 times a game.
- **Verified, unexplained:** 10 of 60 games had a move over 10 s (max 28.2 s), on a heavily loaded laptop. No game came near flagging.

## Consequences

The leaf evaluator is a small, switchable change on top of v7. It still inherits the port's 256-board cap
and slow Python belief. The zip grows by about 100 MB (the binary). Engine startup happens before `ready`,
under 1 s on a local disk. Under heavy load on the laptop it once took over 8 s, so startup inside the 15 s
window needs checking on the arena. Open follow-ups: finish the 60 games, find the engine drop-out and the
long move, and play the round-robin against `sf_all` and the Obscuro rebuild.

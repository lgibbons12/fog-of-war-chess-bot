# 0054. Obscuro: two Stockfish leaf engines, Rust commit guards, capped belief and hard deadlines

- **Status:** Proposed
- **Date:** 2026-12-08
- **Step:** Obscuro (experimental, no approved step spec)
- **Decided by:** Claude Code (asked for by AJ: "optimize the bot ... and run on the two cores")
- **Source:** branch `obscuro-dec7`, commits `dff4ecd`, `9d9862a`, `404497a`, `51c5896`;
  builds on ADR 0042; results in `docs/results/2026-12-08-obscuro-two-core/`

## Context

`obscuro` (ADR 0042, upstream Misty's GT-CFR with Stockfish 19 leaves) led our candidates, but:

- **Speed.** A stage profile on 2 pinned cores (`scripts/profile_obscuro_stages.py`, 12 moves vs
  baseline) put ~80% of the 2.5 s search in Stockfish depth-1 MultiPV child evaluations
  (~2.0 s of `expand_seed`; ~0.2 ms per child), done one leaf at a time on one engine, so one
  core sat idle. Misty's two commit guards (`_commit_material_check`, `_catastrophe_prune`)
  ran in pure Python after the search: 0.4 to 2.6 s per move on only 96 boards (Misty's
  default is 1000).
- **Robustness (reports from other threads, Dec 8).** In Liam's oracle suite on Azure a game's
  belief grew 3.6K → 10.4M boards in five plies, one observation took 25 s, then the 4 GiB
  container was killed (`p_max_size=None`). In the cloud round-robin one move took over 79 s
  (time loss). A replay quiz reached 8.2 GiB RSS.
- In won endings Misty shuffles into threefold repetition (upstream issue #9).

## Decision

1. **Two leaf engines (`FOW_LEAF_PAR=2`).** Each GT-CFR iteration selects up to two leaves
   (the second from another root: the first pick's root size is provisionally bumped by 30),
   sends both positions to two Stockfish processes at once, then expands and seeds both
   (`_rust_expand_and_seed_many` in `gt_cfr.py`, `evaluate_children_many` in
   `leaf_eval_stockfish.py`; vendored Misty patched, marked "Obscuro patch").
2. **Rust commit guards.** `fow_rust.guard_risk_table` (`rust/fow_rust/src/guards.rs`; crate
   source now vendored under `rust/`) computes, per candidate move over the belief sample,
   (pseudo-legal worlds, king-capturable worlds, material-hang worlds, loss sum) with exactly
   Misty's SEE / king rules, in parallel over moves. `bot/misty_patches.py` swaps EngineV2's two
   guards for copies whose inner loops read that table; decision logic is unchanged. Guard
   samples go back to Misty's default 1000 boards.
3. **Saved time to search:** search cap 2.5 → 3.5 s (Misty's time manager still scales down
   with the clock; `_adapt_to_clock` tiers unchanged).
4. **Belief cap 200K boards, applied during the update** (Misty's `FOW_BOTTOMK_EXPANSION`),
   and **repair** when an update empties P (old 512-board sample forced to the view, from
   `misty-sf-dec8`'s `MistySfAgent._repair`, now `bot/belief_repair.py`).
5. **Memory guard:** RSS over 2 GB halves the cap (floor 20K), downsamples, clears leaf caches.
6. **Hard deadlines:** a pick gets `clamp(remaining/8, 0.5, 15)` s, else the observation-only
   fallback is played; a belief update over 20 s switches to fallback for the game; UCI reads
   use `select` deadlines; one failed search costs one move (3 in a row disable Misty).
7. **Endgame fixes:** known-position override uses MultiPV 4 and the best worst-case score
   over the boards (shorter mates rank higher), avoids positions it already produced, skips
   invalid boards; a repetition guard swaps a Misty move that would recreate our placement a
   third time while the best action value is ≥ 0.15, if the Rust scan finds the swap safe.

## Alternatives considered

- **In-process Stockfish (link the engine into Rust).** Removes pipe overhead (raw SF compute is
  ~5 ms of ~8 ms per 40-child expansion), but a C++/Rust build of Stockfish as a library is
  days of work and risky before Dec 11. Not done.
- **Port the whole GT-CFR loop to Rust with a free-running CFR thread (Obscuro's design).**
  The eq pass is already Rust; the remaining cost is Stockfish, so this would gain little now.
- **Three leaf engines.** Microbenchmark on 2 pinned cores: 10.5 ms/board (1 engine),
  6.8 (2), 6.4 (3), 7.4 (4). Two keep a core's worth of headroom for Python and the opponent.
- **Higher belief cap.** Update time scales with |P| (2.5M predecessors took 25 s); 200K
  matches `misty_sf` and keeps updates around 1 s.

## Evidence

- **verified:** `tests/test_obscuro_guards_rust.py`: the Rust table equals Misty's Python loops
  on >1000 (move, world-group, cp) cases from random FoW play, cp ∈ {300, 500}, net floor 0/300.
- **verified:** leaf parallelism microbenchmark above (fowperf container, cpuset 2 cores,
  4 middlegame positions × 60 runs). In a game, tree size per 2.5 s search rose from ~6K to
  12–19K nodes.
- **verified:** after the change the guards cost under 0.05 s per move on 1000 boards
  (pick time − search time over 12 moves), down from 0.42 + 0.99 s mean on 96 boards.
- **verified:** `tests/test_obscuro_game.py`: a 3-board cap forces repairs and the agent keeps
  searching; MEM_SOFT=0 makes the guard shrink the cap; repetition guard swaps e2e4 → d2d4
  only when winning. `tests/test_obscuro_known.py`: mate in one preferred, repeated position
  avoided, a Stockfish read on an invalid position returns within its deadline.
- **verified:** oracle-suite shard 34 games (seed 10, pairs 10–13) rerun in a 4 GiB, 2-CPU
  container: container peak 505 MB; the cap fired (|P| estimate 1.5M → 200K). The original
  crash game is not reproducible move for move (our bot is not time-deterministic).
- **verified:** `scripts/check_package.sh dist/obscuro.zip` wins as White (62 plies) and Black
  (17 plies) against baseline.
- Head-to-head referee results: see `docs/results/2026-12-08-obscuro-two-core/README.md`.

## Consequences

- The zip has three Stockfish processes (two leaf, one known-position); RSS stays far below
  4 GiB in our runs.
- Repaired beliefs are approximate; after a repair the agent can repair again and searches on
  worse beliefs (one game showed three repairs). Raising the cap or smarter repair is open.
- One segfault was seen between two games run in one harness process (not reproduced in a
  second 3-game run); the arena runs one game per process. Open.
- `obscuro_d2` (depth-2 leaves, 5 s cap) is registered as an experiment pending results.

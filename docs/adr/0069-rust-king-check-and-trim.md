# 0069. King-safety check and belief trim moved into Rust (same decisions, faster)

- **Status:** Accepted: uploaded as arena v16 (`msf_om2tg_rust.zip`) by AJ, Dec 9 ~07:10 UTC. v16 = v15 + low-clock guard (ADR 0068, behaviour change only under 90 s) + these ports (no decision change); weights unchanged from v15 (interim). See docs/uploads.md v16.
- **Date:** 2026-12-09
- **Step:** 4 (ADR 0058)
- **Decided by:** AJ (ports 1 and 2 of the profile, "don't change functionality, just speed"), Claude Code
- **Source:** profile `/mnt/project-files/opp-model-dec8/profile/PROFILE.md`, `docs/results/2026-12-09-rust-ports/`

## Context

v15 lost tn0r416f on time (ADR 0068). Profiling a 1M-board move found ~20 s: two Rust belief updates
(~5 s each), the model trim (1.6-2.4 s, of which only 0.15-0.85 s is Rust scoring; the rest is a FEN
round trip and a Python fill loop), and `_risk`, the pure-Python king-safety / hanging check, 2.5 s per
move over ~2,500 boards x 35 moves, run after the scoring deadline. AJ approved porting `_risk` and
the trim to Rust with identical behaviour; the light low-clock trim and the bounded expansion were
not approved and are not included.

## Decision

1. **`fow_rust.king_hang_table(fens, moves, side_white)`** (new `risk.rs`): for each move over the
   boards, python-chess `is_pseudo_legal` with `FowRulesBoard` castling, python-chess `push`, then the
   same `(king_bad, hang)` counts as `MistySfAgent._risk`. Parallel over moves (rayon). Belief boards
   now remember their FEN (`_fow_board`); `_risk_many` calls Rust once per board set and falls back
   to the Python loop on any error.
2. **`PEnumState.retain_indices(indices)`**: keeps the worlds at those indices and re-sorts them
   canonically, the same result as `PEnumState(get_by_index(indices))` without the 1M FEN strings.
   The random fill keeps the exact same Python `rng.sample` calls (so the same worlds are kept) and
   filters them with numpy instead of a Python set loop.
3. `FOW_PY_PORTS=1` forces the original Python paths (used for the A/B checks).

## Evidence

- **King check equal** (verified, `risk_eq.py`): Rust vs Python `_risk` on every board x legal and
  pseudo-legal move at each of our moves in q7i5634v (castling game) and ahj33tsz: 2,072 move
  evaluations, 2.02M board-moves, **0 mismatches**. Time 18.8 s Python vs 0.14 s Rust.
- **Trim equal** (verified, `movematch/`): a hash of 500 evenly spaced worlds of P at each of our
  moves is identical between the Python and Rust builds in ahj33tsz (53 moves) and r65rwdjw (50),
  through 5 cap events. Trim time 2.6-5.0 s Python vs 1.0-3.4 s Rust (4 processes on 4 cores).
- **Same moves** (verified, `movematch/`): fixed seeds, no binding deadline. Rust vs Python differ on
  7 of 103 moves; Python vs a second Python run differs on 7 of 103 too, at overlapping plies, with
  the same boards and eval counts but different Stockfish values (engine run-to-run noise). The port
  adds no difference beyond that noise.
- Package check passed (`check_package.txt`). Library needs GLIBC 2.28 (same as the shipped one).
- **Sanity vs v14** (`msf_om2`, verified, `sanity/`): 3-0-1, 2 pairs, seed 500, 4 workers on 4 cores; no errors, no Rust fallbacks; max 5.4 s per move, think 56-141 s per game.
- **Zip:** `msf_om2tg_rust.zip`, sha256 `d7b57869aef80803eef070c25fa6be7def08827c5689362d114b467944887993`, 82,158,782 bytes (interim weights, like v15).

## Consequences

- Big-belief moves save ~2.5 s of king check and ~1.5 s per trim; observe spikes from the Rust
  expansion itself remain (bounded expansion not approved).
- The Rust source for the shipped library is now recorded (BUILD.md); earlier libraries were built
  from dff4ecd + the score_top_k patch.

## Addendum (Dec 9, ~07:40 UTC): why v16, and why the 90/60 guard bounds

- **Why v16:** v15 (`msf_om2t`) lost tn0r416f vs Sausage (1617) on time: belief-update and king-check
  spikes of 12-22 s per move drained its clock (ADR 0068). The profile above showed where the time
  went; v16 removes the Python parts (this ADR, no decision change) and adds the low-clock guard
  (ADR 0068, a behaviour change only when the clock is low).
- **Bounds 90/60 vs 60/30:** AJ asked for 60/30. A forced-clock replay of the 60/30 build
  (`lowclock.txt`) gave worst moves of 5.9-8.4 s at 25 s left, but 23.7 s at 50 s left, since between
  30 and 60 s that build still keeps the full 1M belief. One such move at 50 s would leave ~26 s. AJ
  chose to ship 90/60 (`msf_om2tg_rust.zip`, d7b57869...); the 60/30 zip
  (`msf_om2tg_rust6030.zip`, a7e19da4..., package check passed) was not uploaded.

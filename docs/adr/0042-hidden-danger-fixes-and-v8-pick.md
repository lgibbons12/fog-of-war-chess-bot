# 0042. Fix two hidden-danger bugs; `hybrid_all_deep_book` is the leading v8 candidate

- **Status:** Proposed
- **Date:** 2026-12-08
- **Step:** Hybrid (experimental, ADR 0036 line)
- **Decided by:** Claude Code (fixes and matches requested by AJ)
- **Source:** branch `v8-hdfix`, commits d6d515f, 86948e6, de82843; `docs/results/2026-12-07-v8-vs-v7/`

## Context

`v8-candidates` added a hidden-danger penalty and king lookahead (`bot/hidden_danger.py`) to the
deep-search hybrid, in several strengths, with and without the opening book. Two problems were
reported before any v8 upload:

1. An exception inside the penalty called `_component_failed("hidden_danger")`, which set the
   numeric weight to `None`. The next move's `self.hidden_danger <= 0.0` raised a `TypeError`, every
   move, so the protocol fallback played a uniformly random move for the rest of the game.
2. `square_probabilities` added each possibility hypothesis's share to every one of its types, and
   `hidden_danger` summed over attacking types, so a piece that may be a bishop or a queen counted
   twice (contrary to the module docstring).

## Decision

- `_component_failed(name, off=None)` takes the value that means "disabled"; the penalty passes 0.0
  and also zeroes `king_look`. Regression test: `tests/test_hidden_danger_failure.py` (fails before
  the fix with the `TypeError`).
- The probability table keeps one `(types, share)` entry per hypothesis per square; a hypothesis
  counts once if any of its types attacks. Unit test: `tests/test_hidden_danger.py`.
- `harness.cli --lenient` and `azure_match.py --lenient` run games with arena-like error handling
  (component failures switch the component off instead of aborting the batch).
- Proposed v8 pick, if a material-only v8 is uploaded at all: `hybrid_all_deep_book`. The
  hidden-danger variants are not adopted.

## Alternatives considered

- **Keep `None` and guard each comparison:** more places to forget; a 0.0 weight is already the
  documented "off" value.
- **Retune `hidden_danger` / `king_look` after the double-count fix:** the fix roughly halves the
  penalty for pieces of several types; the existing 0.7 / 0.35 strengths were set before it. Not done:
  neither strength beat `deep_book`.

## Evidence

- **verified:** regression test fails on `v8-candidates` (`TypeError: '<=' not supported between
  'NoneType' and 'float'`) and passes on `v8-hdfix`. Full suite on Windows: 131 passed, 3 skipped,
  3 failed: two timing tests under heavy CPU load (both pass when rerun alone) and the POSIX-only
  starter test that cannot run on Windows. The Linux suite was not run (no WSL Ubuntu on this machine).
- **verified** (seed 0, laptop under load, vs v7 `hybrid_all_diag`): `deep_book` 0.850 [0.640, 0.948]
  over 20 games (SPRT accepted ≥ 0.60); `deep_hd_half_book` 0.667 [0.467, 0.820] over 24;
  `deep_hd_book` 0.604 [0.408, 0.772] over 24. Hidden danger never failed in these 68 games, so the
  random-move bug is rare in practice (verified from stderr: 0 "hidden_danger off" lines).
- **unverified:** that local scores against v7 transfer to the arena (v6: 0.787 locally, 2-0-6 arena).
- Seed 1 matches were still running; see the results README.

## Consequences

AJ chose to upload `sf_all` (Stockfish move scoring, another thread) rather than `deep_book`.
`deep_book` stays the best material-only fallback; its zip was built but not uploaded. A round-robin
among the top candidates (`sf_all`, `sf_top8`, `deep_book`, the Obscuro rebuild) is the next test,
since v7 is a weak yardstick.

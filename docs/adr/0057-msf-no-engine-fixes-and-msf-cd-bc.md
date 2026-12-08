# 0057. No-engine fixes for every msf agent, and the morning candidate `msf_cd_bc`

- **Status:** Proposed
- **Date:** 2026-12-08
- **Step:** experimental Misty line (see ADRs 0050, 0055, 0056)
- **Decided by:** Claude Code (overnight run asked for by AJ)
- **Source:** arena v11 game `pv4hte4u` (vs duck, 2067); Azure wave 1 (`docs/results/2026-12-08-overnight-variants/`)

## Context

Arena v11 (`msf_cd`) lost game `pv4hte4u` after 4.Qxd7+?? Bxd7. Replaying the same position, `msf_cd` with
Stockfish plays 3.Nf3 on seeds 0-2 (**verified**). The public replay's clocks show this game's think time was
1.0 s per move on average, never above 1 s, where every other v11 game averages 2.3-3.8 s with most moves at 4.5-5 s
(**verified**, 13 v11 games). So Stockfish was most likely missing for that whole game (**unverified** until
the private stderr log is read: it would show `stockfish: failed to start`). Without an engine, `_value` scored
each move by material on the board right after it, so capturing a defended pawn with the queen scored +1.

Before this change, one start failure set `_ENGINE_FAILED` for the rest of the process, and the bot never retried.

## Decision

For every `MistySfAgent` (default behavior, because it only changes the no-engine path):

1. If no engine is up at move time, start one again in the background every 6 plies (resetting `_ENGINE_FAILED`).
2. The no-engine score is material after our move minus the best single capture the enemy then has. The capturer
   is counted as lost when we defend the square (`_best_capture`). Removing a
   defended-pawn queen grab: with the binary hidden, `msf_cd` now plays 3.Nf3 in the `pv4hte4u` position
   (**verified**, one seed).

New registry entry `msf_cd_bc` = `msf_cd` + `book_king_boards=2000` (ADR 0055) + `p_max_size=1_000_000`
(ADR 0056). These are the two Azure wave-1 variants that scored above 0.5 against `msf_cd`.

## Evidence

- Azure wave 1, 40 games each vs `msf_cd` (20 color-swapped pairs, seed 0, 2 vCPU per game, commit 246e3b0):
  `msf_cd_cap1m` 23-0-17, 0.575 ± 0.15; `msf_cd_book` 22-1-17, 0.562 ± 0.15; `msf_cd_deepen` 14-1-25,
  0.362 ± 0.15; `msf_cd_fog` 14-0-26, 0.350 ± 0.15 (**verified**, laptop `dist\overnight-wave1\`).
  None of these is significant on its own. deepen and fog are likely worse (both lost 9 or more of 20 as Black;
  fog lost all 20 of its Black games, which is unexplained).
- Every variant scored much better as White (0.62-0.75) than as Black (0.00-0.40) against `msf_cd`. This is a
  large first-move edge in the msf mirror (**assumed**).
- Quiz (111 lost positions vs 1500+ teams; ADR 0056): no variant beats `msf_cd`'s 50% beyond noise.

## Review (Claude Code self-review)

- The engine restart runs in a daemon thread and is joined for at most `ENGINE_WAIT` (3 s) per move, as before.
  The worst case is 3 s lost every 6 plies while the binary keeps failing.
- `_best_capture` is pure, uses only the hypothetical board, and is deterministic.
- `msf_cd_bc` inherits cap1m's slower belief updates. The worst single update in the `fm9b4pkb` replay was
  7.4 s, so its clock use must be checked in matches before upload.

## Consequences

- Any upload from this branch carries the no-engine fixes.
- `msf_cd_bc` goes to Azure wave 2 against `msf_cd`, `msf_clock` and `misty_sf`.

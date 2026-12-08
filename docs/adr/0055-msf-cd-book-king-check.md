# 0055. Book moves must keep the king safe on every belief board (`msf_cd_book`)

- **Status:** Proposed
- **Date:** 2026-12-08
- **Step:** experimental Misty line (no step spec; see ADR 0050)
- **Decided by:** Claude Code (asked for by AJ)
- **Source:** arena game `9ltddqm7` (misty_sf v10, lost at ply 7); `docs/results/2026-12-08-msf-cd-book/`

## Context

`misty_sf` and `msf_cd` share the opening book (ADR 0047). A book move is played if it is safe on a
sample of **32** belief boards (`_belief_move` → `_book_move` → `_book_safe`). On the arena, v10 (`misty_sf`) lost
as White in 7 plies to a 1110-rated team: 1.d4 d6 2.Bf4 c6 3.e3 Qa5+ 4.Bd3??, where the queen on a5 was hidden
and attacked e1 along the a5–e1 diagonal.

At that position the exact belief holds **178** boards, and the queen is on a5 in **1** of them (verified,
`probe.py` below). The 32-board sample almost never contains it, so the book judged Bd3 safe. This breaks
the project's design principle that worst-case possibility decides king safety.

## Decision

Add `book_king_boards` to `MistySfAgent` (default 0, which keeps the old behavior for every existing agent).
When it is above 0, a book candidate also has to leave our king uncapturable on up to that many belief boards.
The belief returns all of its boards when it holds fewer than that. Boards where the move isn't
pseudo-legal are skipped. The 32-board hanging-piece check is unchanged.

New registry agent `msf_cd_book` = `msf_cd` + `book_king_boards=2000`. Nothing else changes.

## Alternatives considered

- **Drop the book:** loses the clock savings and the tested lines (ADR 0047). Too large a change the night before an upload.
- **Run the king check on all of `P` with no cap:** later in the opening `P` can reach the 200k cap. The book
  usually closes before that, but a 2000-board cap bounds the cost.
- **Change the search (scored path) as well:** out of scope. The arena rook-endgame loss (`a4hyjzv3`) is
  already fixed by `msf_cd`'s wider search (below).

## Evidence

- **verified**: replaying game `9ltddqm7`'s first 6 plies with seeds 0–19: `msf_cd` reached the position 15 times
  and played the losing Bd3 14 times. `msf_cd_book` reached it 15 times and played Nbd2 (which blocks the
  diagonal) all 15 times.
- **verified**: replaying arena loss `a4hyjzv3` (misty_sf as Black, 84-ply rook ending, hidden Rg5 on the 5th
  rank) at its final position, seeds 0–19: `misty_sf` lost 20/20 (b3b2 ×18, a3a1 ×2). `msf_cd` lost 1/20
  (Kb5-a4 ×19, Kb5-a5 ×1). The book is closed by then, so `msf_cd_book` behaves like `msf_cd` here (assumed from the code path).
- **verified**: `scripts/check_package.sh dist/msf_cd_book.zip` on Python 3.14.6, `taskset -c 0,1`: won as
  White and as Black against `baseline.py`. Book moves took 0.02–0.08 s, plus 1.8 s on the first move.
- **verified**: quick match `msf_cd_book` vs `msf_cd`, in-process harness, seed 0, 4 workers on a 4-core cloud VM.
  8 pairs: **6-0-10, score 0.375, 95% CI [0.185, 0.614]**. That is inconclusive and doesn't show harm: no game ended
  before ply 36, so none was decided in the book phase, and the extra sample shifts the RNG, so every game diverges
  anyway (assumed). Mean think time 2.06 s/move, max 4.88 s, no forfeits. This is a sanity check for harm (crashes, clock,
  big score drops), not a strength test, because the two bots differ only in rare book positions.

## Review (Claude Code self-review of the diff)

- The default `book_king_boards=0` leaves every existing registry entry unchanged. The new check only adds
  vetoes. It never adds a book move.
- The extra `_boards()` call draws from `sample_rng`, which shifts that RNG stream for later samples in
  `msf_cd_book` only. That is deterministic per seed. Invariant 4 holds.
- Cost: at most 2000 `push` + `is_attacked_by` per candidate, and only while the book is open.
- No new imports. Standard library + `chess` only. `bot/` still never reads true boards.

## Consequences

- If this works on the arena, the same check should run on the scored path's final pick (a worst-case veto on more
  boards than `wide_veto` uses). That is a follow-up, not done here.
- Bot registry entry (for `docs/bots/README.md` on `adr-dec8`): `msf_cd_book`: msf_cd + book king check
  on ≤2000 boards. Code on `claude/project-thread-dskbuo`. Status: candidate for arena v11.

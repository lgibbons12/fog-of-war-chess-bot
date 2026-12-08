# 0057. No-engine fixes for every `msf_*` agent; define `msf_cd_bc` (book king check + 1M belief cap)

- **Status:** Proposed
- **Date:** 2026-12-08
- **Step:** experimental Misty line (no step spec; see ADR 0050)
- **Decided by:** Claude Code (asked for by AJ)
- **Source:** commit `be29bb7`; arena game `pv4hte4u` (v11); ADR 0055; Azure waves 1 and 2 in [`docs/results/2026-12-08-overnight-variants/`](../results/2026-12-08-overnight-variants/README.md)

## Context

- Arena v11 (`msf_cd`) lost game `pv4hte4u` to duck (2067) without Stockfish running. It thought for under a second per move and gave its queen away on move 3 (Qxd7 into Bxd7). When the engine was missing, `MistySfAgent` scored moves by plain material. So it saw a capture as a gain even when the piece could be taken straight back. **Verified** (v11 replay). Why Stockfish failed to start is **unknown**: the private v11 logs have not been read.
- Overnight wave 1 (Azure, 40 games each vs `msf_cd`; ADR [0056](0056-msf-cd-overnight-variants.md)) had two variants above 0.5:
  - `msf_cd_cap1m`: 1M belief cap instead of 200k, about 0.575. The 200k cap dropped the true board in arena game `fm9b4pkb`.
  - `msf_cd_book`: the book king check on up to 2000 boards, about 0.562 (ADR 0055).

  `deepen` (about 0.36) and the fog-check penalty (about 0.35) were dropped. These per-variant numbers come from the coordinator's summary and were not re-derived here. Only the pooled wave-1 report is saved.

## Decision

1. **No-engine fixes, for every `MistySfAgent`:**
   - If the engine is missing, the agent restarts it in the background every 6 plies and logs `misty_sf: no engine at ply N; restarting it` to stderr.
   - The no-engine score is now material minus the enemy's best one-move capture (`_best_capture`). A capture counts its capturer as lost when the square is defended.
2. **`msf_cd_bc`** = `msf_cd` + `book_king_boards=2000` + `p_max_size=1_000_000` (registry, `bot/agents/__init__.py`).

## Alternatives considered

- **Upload `msf_cd_book` or `msf_cd_cap1m` alone:** each was only slightly above 0.5 over 40 games. Combining them tests both in one candidate.
- **Fail hard without an engine:** a forfeit loses the game for certain. Playing on with a safer fallback can still draw or win.

## Evidence

- **verified (Azure wave 2, commit `be29bb71f2`, seed 0, Python 3.14.8 containers, 2 vCPU / 4 GB):**

  | Opponent | Games | W-D-L | Score [95% CI] | As White | As Black |
  |---|---:|---|---|---:|---:|
  | `msf_cd` | 60 | 35-0-25 | 0.583 [0.457, 0.699] | 0.867 | 0.300 |
  | `msf_clock` | 20 | 11-0-9 | 0.550 [0.342, 0.742] | 0.900 | 0.200 |
  | `misty_sf` | 20 | 8-0-12 | 0.400 [0.219, 0.613] | 0.600 | 0.200 |

  - All 100 games ended on King capturable, with 0 errors and 0 forfeits.
  - Think time: mean 2.37 / 2.56 / 2.50 s per move, max 5.47 s.
  - The lowest final clock, estimated from think totals, was 93.5 s.
  - None of the three CIs excludes 0.5. The `misty_sf` result is 20 games and not significant.
- **verified:** `check_package.sh` on the `msf_cd_bc` zip passed in the `fow-run` Docker image (Python 3.14.10, 2 CPUs, 4 GB). It won both games against baseline, at 2.8 and 4.0 s per move, so Stockfish was in use.
- **unverified:** the restart path itself has not been exercised with Stockfish removed.

## Consequences

- `msf_cd_bc` became the arena v12 upload (ADR [0060](0060-upload-msf-cd-bc-arena-v12.md)).
- White's edge in the mirror matches (0.87 vs 0.30) is large. Colour-balanced pairs are needed for every comparison.

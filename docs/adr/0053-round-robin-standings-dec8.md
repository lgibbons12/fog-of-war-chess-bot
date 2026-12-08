# 0053. Round-robin standings (Dec 8, 05:45 UTC): keep clock, king-first, deep evals and the mate fix; drop the v2/v3/v4 lines, heavy and repair

- **Status:** Proposed
- **Date:** 2026-12-08
- **Step:** candidate selection (follows ADR 0050's ablation)
- **Decided by:** Claude Code
- **Source:** `docs/results/2026-12-08-round-robin-cloud/` (`current-roster-0545utc.txt`, `all-agents-0545utc.txt`, raw shards); ADR 0050

## Context

ADR 0050 defined the `msf_*` ablation: the mate fix plus one change each, and all together. The interim table at 05:35 UTC had `msf_king`, `msf_clock` and `msf_deep` on top. More games came in by 05:45.

## Decision

1. Build and test next: **mate fix + clock + king-first + deep evals** (`msf_kcd`), without heavy-piece caution or jittered repair.
2. Drop `misty_sf_v2`, `misty_sf_v3`, `misty_sf_v4`, `v4_wide` and `v4_king` as lines. Their parts are tested one at a time in the ablation instead.
3. Re-rank with the full round-robin and the oracle suite before uploading over `misty_sf`.

## Alternatives considered

- **Upload `misty_sf_v2` (27-0-9 pooled, +208):** v2 bundles heavy-piece caution, which the ablation ranks below `misty_sf`, and its games came from an earlier roster.
- **`msf_all`:** +54, below `msf_clock` alone. Assumed: heavy and repair pull it down.

## Evidence

- **verified (current roster, 216 games, 0 failures, 1 repetition and one 50-move draw):** Elo, 95% CI, W-D-L:

  | Agent | Elo | CI | W-D-L |
  |---|---:|---|---|
  | `msf_clock` | +126 | [+19, +241] | 33-1-14 |
  | `msf_king` | +80 | [−3, +201] | 24-0-15 |
  | `msf_all` | +54 | [−28, +157] | 29-1-21 |
  | `msf_deep` | +46 | [−40, +160] | 25-0-18 |
  | `msf_mate` | −24 | [−119, +66] | 20-0-23 |
  | `misty_sf` | −47 | [−145, +55] | 16-1-21 |
  | `msf_repair` | −69 | [−167, +21] | 17-0-27 |
  | `obscuro` | −76 | [−181, +35] | 17-1-28 |
  | `msf_heavy` | −91 | [−194, +20] | 16-0-30 |

- **verified (pooled across rosters):** `misty_sf_v2` +208 (27-0-9), `misty_sf_v4_king` +138 (12-1-6), `misty_sf_v4` +136 (14-0-7), `misty_sf_v4_wide` +136 (18-1-9), `misty_sf_v3` +83 (21-2-13). Pooled Elo mixes rosters and is a weaker signal.
- Only `msf_clock`'s CI clears 0. The order of the next four is not settled.

## Consequences

When `msf_kcd` is built, add it to `docs/bots/README.md` and update this ADR or supersede it.

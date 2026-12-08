# 0047. Upload `misty_sf` to the arena (v10)

- **Status:** Accepted (AJ's call)
- **Date:** 2026-12-08
- **Step:** arena uploads
- **Decided by:** AJ (upload, ~04:31 UTC / 11:31 PM ET); Claude Code (this record)
- **Source:** ADR 0050; `docs/results/2026-12-08-v7-review/v10/README.md`; round-robin interim reports

## Context

`sf_all` (v9) started 1-3 on the arena with v7's unseen-check losses. The first round-robin games had `misty_sf` (Misty's exact belief + Stockfish scoring, ADR 0050) winning 6 of 7 against the field.

## Decision

Upload `misty_sf` (branch `misty-sf-dec8`, zip `round-robin-dec8/misty_sf.zip`). It became arena **v10**.

## Alternatives considered

- **Keep `sf_all`:** same belief weakness as v7 (ADR 0046).
- **`obscuro`:** strong but had unbounded move times then (one 24 s move).
- **`misty_sf_v2`:** 12-1 in the round-robin at the time, but only 13 games, and not yet tested on the arena's Linux.

## Evidence

- **verified (arena, first 6 games):** 5-1-0 against Shadow Strategy (1215) and TA Baseline P (1227). Ended 5 to 15 points ahead in 5 of 6 games. No unseen-check losses, crashes or timeouts. ~2 s a move. The draw was a won R+B+B+N vs K ending repeated into threefold, which led to the mate fix (ADR 0050). By 05:44 UTC the arena record was 8-1-1 (API; not analysed yet).
- **verified (round-robin, current roster 05:45 UTC):** `misty_sf` −47 Elo, below its own ablation variants `msf_clock`, `msf_king`, `msf_all` and `msf_deep` (ADR 0053).

## Consequences

The next upload should be the best `msf_*` combination once the round-robin separates it (ADR 0053).

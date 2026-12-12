# `misty_sf` and the `msf_*` ablation (Dec 8, 2026)

Supporting data for [ADR 0050](../../adr/0050-misty-sf-exact-belief-stockfish.md).

- `interim-0535utc.txt`: interim round-robin among the `msf_*` ablation set, `misty_sf`, `obscuro`
  and two `v8_sf` builds, 176 games, as of 12:35 AM ET Dec 8. Produced by the round-robin cloud
  session (raw games stay in that session's files: `/mnt/project-files/round-robin-dec8/`); copied
  here unchanged. Bradley–Terry Elo with bootstrap CIs.
- Mate-fix endgame tests and the arena record are quoted in the ADR from the threads that ran
  them (sources named there); the arena details are on branch `v7-review-dec7` under
  `docs/results/2026-12-08-v7-review/v10/`.

Labels: all numbers here are **verified by the session that ran them**, not re-run for this folder.

# 0068. Low-clock guard: no model trim under 90 s, small belief under 60 s

- **Status:** Accepted: shipped in arena v16 (`msf_om2tg_rust.zip`, with the ADR 0069 Rust ports), Dec 9 ~07:10 UTC
- **Date:** 2026-12-09
- **Step:** 4 (ADR 0058)
- **Decided by:** Claude Code (urgent fix after a loss on time; AJ decides the upload)
- **Source:** arena game tn0r416f (v15 vs Sausage 1617, reported by the arena-review thread), `docs/results/2026-12-09-clock-guard/`

## Context

v15 (`msf_om2t`, ADR 0066) lost tn0r416f on time as Black (73 plies). Think times spiked with no
regard for the clock: 16.5 and 19.9 s at plies 22-24, then 19.2, 13.1, 14.2, 22.2, 11.7 and 20.9 s at
plies 34-44 (the last with 25 s left). It then lived on the 2 s increment and flagged at ply 74.

The spikes are belief updates (`observe`), which run outside the move budget: Rust expands P from up
to 1M boards to several million before trimming (10-12 s even in v14), and v15's model trim adds
2-5 s more. v14 already had the same expansion cost (bzpn9hdh fell to 28 s); the trim made it worse.

## Decision

New `MistySfAgent` params `guard_clock`, `guard_small_clock`, `guard_small_cap`. The agent tracks its
clock after each move (`remaining - think time + increment`, minus observe time since). Before each
belief update:
- clock < `guard_small_clock` (60 s): no model trim, and P is cut uniformly to `guard_small_cap`
  (200k) BEFORE the update, so the expansion itself is cheap;
- clock < `guard_clock` (90 s): no model trim; uniform Rust trim at the 1M cap (v14 behaviour);
- otherwise: v15 behaviour (80/20 model trim).
Registry `msf_om2tg` = `msf_om2t` + `guard_clock=90, guard_small_clock=60`.

## Alternatives considered

- **Re-upload v14:** safe but drops the trim; v14 also has 10-12 s update spikes.
- **Count observe time against the move budget only:** the move budget can't shrink an update that
  is already running; the update itself must get cheaper.

## Evidence

- Replay ahj33tsz with the clock forced (verified, `guardtest.txt`): max update 2.7 s at 30 s left vs
  10.4-12.0 s without the small cap.
- Sanity vs v14 (`msf_om2`): 3-0-1, 2 pairs, seed 400, no errors; think 66-101 s per game, max 6.5 s
  per move (verified, `sanity-log.txt`). These games never got low on clock, so they only show the
  guard does no harm at normal clock.
- Package check passed (verified, `check.txt`).
- Zip `msf_om2tg.zip`, sha256 `d3f21f49fcd2363ab733db754f4663cb91e23279b4d4da1f807b507f0e93f5ed`,
  82,151,621 bytes, `scripts/package.sh msf_om2tg`.

## Consequences

- At low clock the bot gives up some belief exactness (200k boards) to keep moving.
- Not yet tested in a real low-clock game; watch arena games for clock under 60 s.

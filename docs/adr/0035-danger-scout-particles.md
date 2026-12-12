# 0035. Experimental "danger scout" particles: reserve slots each turn for boards where a hidden enemy piece threatens our king

- **Status:** Rejected (shelved by AJ, Dec 7)
- **Date:** 2026-12-06
- **Step:** 4 (follow-up to the arena belief check; not in any approved spec)
- **Decided by:** Claude Code, at AJ's request (AJ proposed the idea and asked for the test). Needs Liam's approval before any agent using it is gated or shipped.
- **Source:** project files `scouts/` (patches 0001-0003 and `scouts.bundle`, not merged; the results folder `docs/results/2026-12-06-scout-particles/` is in patch 0003); `docs/results/2026-12-05-arena-belief-check/` (coverage is 41% of losses)

## Context

On all 712 NeuMan arena games, in 227 of 554 losing moves no particle had the true attacker on its square (`docs/results/2026-12-05-arena-belief-check/`). On collapse the tracker re-expands from the last pre-resampling set, then rebuilds boards by placing pieces uniformly at random in the possibility tracker's supports, so nothing steers the set toward the boards that kill us. The existing `diversity` option only keeps such boards if they are already in the set, and had no local effect (Step 3 ablations).

AJ asked for a mixed set: most particles continue as now, and a reserved share is rebuilt each turn from dangerous hypotheses (knights, bishops, rooks, queens that could be near our king), with the particle count raised to 128.

## Decision

Add an off-by-default option `ParticleTracker(scouts=k, scout_mass=m)` and `ParticleAgent(scouts=..., scout_mass=...)`:

- Resampling keeps at most `n - k` continuing boards.
- On each observation where we are to move, up to `k` scouts are added. Each attempt picks a continuing board by weight, lists every (from, to) where an enemy N/B/R/Q on a hidden square could instead stand on a hidden empty square that some possibility hypothesis of that type allows and that attacks our king or a square next to it, and moves one of them. A scout is kept only if the referee's `observation()` matches and `outcome()` is None, and it is not already a particle.
- Scouts share `m` of the weight (default `k / n`); continuing boards are scaled by `1 - m`. Scouts then evolve like any other particle (they branch on the opponent ply and are filtered), and resampling may keep their descendants.
- Defaults (`scouts=0`) leave every existing agent unchanged.

Registered experimental agents: `particle_ev100_scouts16`, `particle_ev100_n128_scouts16`, `particle_ev100_n128_scouts16_m3` (`m = 0.03`), `particle_ev300_n128_scouts16`.

This is a heuristic for coverage, not a posterior: the moved piece has no consistent move history, and the possibility check uses the union of supports per type rather than a per-piece matching.

## Alternatives considered

- **Diversity resampling** (existing): no local effect; cannot add hypotheses that are missing.
- **Rebuild scouts from scratch from supports:** loses every other piece's history; grafting one piece onto a continuing board keeps the rest.
- **Placement model trained on arena replays** (P(type on square | what we saw)): proposed in the same thread, not built yet. It would replace the uniform choice of scout and regeneration squares.

## Evidence

From `docs/results/2026-12-06-scout-particles/`: all 712 NeuMan arena games, 17,955 decisions, seed 0, plus seed 1 for `particle_ev100`.

- **Verified:** the true attacker is absent from every particle in 111 of 554 losing moves with 112 + 16 scouts, against 227 today (n = 64) and 184 at n = 128 without scouts. Losing moves rated `p_loss` = 0 drop from 92 to 8. The AUC of `p_loss` for "this move loses" rises from 0.88 to 0.94.
- **Verified (one ply):** at λ = 100, the agent's own pick would have lost 583 times today, 543 at n = 128, and 549 with scouts (540 with 3% scout weight). Seed 1 gives 582, so differences of about 10 are noise. At λ = 300 it is 488 without scouts and 473 with them.
- **Verified:** scouts double the safe moves rated above 5% risk (947 → 2,156); 3% scout weight keeps it at 1,200 with the same coverage.
- **Verified:** local time per decision (40 games) is median 0.148 s and max 1.70 s for 112 + 16 scouts; 0.089 s and 3.78 s for n = 128 alone; 0.066 s and 1.92 s today.
- **Unverified:** whether any variant wins more games. The replay check ignores material and everything after the next ply.

## Consequences

- Coverage of the true attacker roughly doubles. On its own it barely changes the moves picked at λ = 100; a larger λ is what converts it into safer picks, and λ = 300 lost to λ = 100 in Step 3's local games, so the trade-off needs real games.
- Any use in a shipped agent needs a local strength gate and a timing run, and Liam's approval of a spec change.

## Update (Dec 7, consolidation)

Originally drafted as a second ADR 0026 on the scouts branch; renumbered to 0035 because PR 3 already uses 0025 to 0027. Game test (project files `step4b-b10-n128-scouts/`, verified): β 10 + 128 particles + 16 scouts vs β 10 scored 0.523 [0.495, 0.551] over 1,200 games, paired Δ vs hunter +0.009 [−0.016, +0.033], at about twice the think time. AJ shelved it as not significant. The scout code is not on any branch; the β 10 line was itself superseded by the Misty hybrids (ADR 0036).

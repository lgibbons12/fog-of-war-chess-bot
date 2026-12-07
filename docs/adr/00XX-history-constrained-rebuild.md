# 00XX. Rebuild collapsed particles from history-weighted supports, not by rewinding further

- **Status:** Proposed
- **Date:** 2026-12-07
- **Step:** 5 (hybrid, experimental)
- **Decided by:** Claude Code
- **Source:** `/mnt/project-files/rebuild-study/README.md` (project files, not in git); number to be assigned on merge

## Context

β 10's particle tracker collapses about 3 times per arena game. The step-back fixes about a third; the rest fall to a uniform rebuild from the possibility supports, whose boards put only 35% of hidden enemy pieces on the right square (1% contain the true board). AJ proposed (1) an exponential rewind (snapshots 1, 2, 4, 8, 16 plies back, older ones larger) and (2) a rebuild constrained by the observation history.

## Decision

Add `RecoveryTracker` (`bot/recovery_particles.py`), opt-in, and the agent `hrr_history` (`hybrid_rerank_refill` + `history_rebuild=True`). After a failed step-back it redraws boards from the possibility supports with (a) per-piece square weights from a "each enemy ply this piece moves with probability p" model (p = 0.02), where a square's level is the number of enemy plies between the piece's last exact sighting and the square entering its support, and (b) forced squares (hidden squares that would be visible if empty) filled first. Each board must still match the observation exactly. Defaults elsewhere are unchanged.

## Alternatives considered

- **Exponential rewind (plain):** rescued 10 of 418 collapses; snapshots are often 1 to 7 boards, so replaying older ones repeats the same wrong guess. 217 updates over 1 s. Rejected.
- **Exponential rewind with history-drawn extra boards in older snapshots:** rescued 172 but typical accuracy 44% (vs 54%) and 172 updates over 1 s. Rejected.
- **History rebuild 4 plies back, replayed forward:** 45%, 145 updates over 1 s. Rejected.
- **Forced squares only / weights only:** 36% / 45%. Both parts are needed.
- **p in {0.05, 0.10, 0.15, 0.30}:** 52%, 48%, 46%, 40%; lower p was better throughout.

## Evidence

Verified, 150 NeuMan arena games, n = 64, tracker seed 11, 4-core cloud container: collapses 426 → 361; typical accuracy after rebuild 35% → 54%; true board present after rebuild 1.0% → 11.0%; typical accuracy over all our moves 58.6% → 64.0%; rebuild time mean 0.10 s, max 0.40 s. Game result vs `hybrid_rerank_refill`: see the study README.

## Consequences

Cheap and opt-in. Belief quality is not move quality: adopt for the arena only if the game test agrees. The weights depend on the possibility tracker's hypothesis objects persisting between plies (assumed from `bot/possibility.py`; a merged hypothesis after a capture restarts its history).

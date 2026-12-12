# 0034. Draw full particle rebuilds from arena-learned placement weights (option, off by default)

- **Status:** Proposed
- **Date:** 2026-12-07
- **Step:** 4b (experimental, hybrid line)
- **Decided by:** Claude Code (idea requested by AJ)
- **Source:** `docs/results/2026-12-07-rebuild-prior/README.md`; patch `rebuild-prior/code/0001-*.patch` on top of hybrid-design 0001+0002.

## Context
When the β 10 particle tracker's boards are all ruled out and stepping back fails, `_regenerate` rebuilds boards by drawing each possibility hypothesis's square and type uniformly. A replay study on 150 NeuMan arena games found rebuilt boards place 35% of hidden pieces correctly and hold the true board 1% of the time (normal tracking: 60%).

## Decision
Add `bot/rebuild_prior.py` (`RebuildPrior`) and a `rebuild_prior=` option on `ParticleTracker` (default None = old behavior). With it, each hypothesis draws (square, type) jointly from its allowed support and types, weighted by counts[ply bucket][origin type][current type][square] of pieces hidden from their opponent in the oldest 80% of public arena games (ADR 0022 split), add-0.5 smoothed, with a 5% uniform floor per hypothesis. Visible enemy squares keep total weight 1 split among them. Agent `hybrid_rerank_refill_rp` turns it on. Not made the arena default: no game gain shown.

## Alternatives considered
- Floors 0%, 10%, 30%: 0% slightly sharper (51.0% vs 50.3%) but riskier on unusual opponents; 30% loses ~3 points.
- Counting all pieces instead of only hidden ones: no difference (50.5% vs 50.8%, 100 games).
- Per-opponent tables, joint (non-independent) placement, use in normal resampling: not tried.

## Evidence
- **Verified**, same states, 250 held-out public games, 4,036 positions: hidden pieces right 37.2% → 50.3%; true board present 9.1% → 17.6%; rebuild 48 → 35 ms mean.
- **Verified**, real collapses in 150 NeuMan arena games: after a rebuild 35% → 54% right, true board 1.0% → 12.7%; full rebuilds 297 → 203; normal tracking 60% → 64%.
- **Verified**, 100 games (10 pairs × seeds 0-4) vs `hybrid_rerank_refill`: 0.500 [0.404, 0.596], 49/2/49, 0 errors, think 1.20 s mean / 2.43 s max.
- **Assumed**: no local gain because local games collapse ~0.7×/game vs ~4× on the arena, and Misty's search decides moves.

## Consequences
Cheap and safe to include (48 KB table, 0.04 s load, standard library). An arena-side gain is plausible but unproven; it would need arena games or an arena-like local opponent that causes collapses.

## Update (Dec 7, consolidation)

Drafted with a placeholder number; assigned 0034 on consolidation. Although the game test was even, the option is on in the combined agent `hybrid_all` (`rebuild_prior=True`, arena v7, ADR 0036), where it also feeds the top-up of thin particle sets (ADR 0029).

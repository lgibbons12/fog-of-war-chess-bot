# 0036. Hybrid Misty line: worst-case filter alone not adopted; board refill as baseline; ship `hybrid_all` as arena v7

- **Status:** Proposed (the uploads themselves were AJ's calls)
- **Date:** 2026-12-07
- **Step:** 5 (hybrid, experimental; not in an approved spec)
- **Decided by:** AJ (baseline choice and each upload); Claude Code (write-up and the "filter alone" recommendation)
- **Source:** `docs/results/2026-12-07-hybrid-design/`, `docs/results/2026-12-07-misty-fixes/`, `docs/results/2026-12-07-extra-caution/`, `docs/results/2026-12-07-rebuild-study/`, `docs/results/2026-12-07-replay-quiz/`, `docs/results/2026-12-07-consolidation/SUMMARY.md`

## Context

Misty (JJ's PR 3, arena v3) and β 10 (`particle_ev100_prior10`, arena v4/v5) were even locally (0.528 [0.491, 0.565], 600 games) and failed in opposite ways. Misty kept material but its 256-board list emptied in most games, after which a visible-only fallback ignored hidden checks; 34 of v3's 39 arena losses came after that. β 10 escaped hidden checks but gave away material. RESULTS.md on the hybrid branch carried an unnumbered ADR draft for the first finding; this ADR records it and the decisions that followed.

## Decision

1. Don't adopt the worst-case king filter on its own (`hybrid_guard`: 0.501 vs Misty, 400 games). It was silent on the losing move in all 838 losses where a safe move existed, because every move was "possibly exposed".
2. Keep the top-3 rerank by particle risk (`hybrid_rerank`: 0.560 [0.511, 0.608] vs Misty, 400 games).
3. Refill Misty's board list from β 10's particles when it runs low. `hybrid_rerank_refill` became the baseline for all later tests (AJ, Dec 7 2:10 PM ET) and arena v6: 0.787 [0.726, 0.839] vs β 10 over 200 games, about 0.77 vs Misty over 92.
4. Ship the combined agent `hybrid_all` (`hybrid_all_diag` on the arena, v7): the baseline plus fixes 2 to 6 (heavy-capture guard, lowest-risk pick, calm king, spend the clock, random ties), extra caution after rebuilds, the learned rebuild table (ADR 0034), and the top-up of thin particle sets with a clock-aware budget (ADR 0029). Rewind is left out.

## Evidence

- Verified: `hybrid_all` vs `hybrid_rerank_refill`, SPRT stop at 19 pairs (ADR 0030): 0.711 [0.552, 0.830], W/D/L 26/2/10, 0 errors, 2.6 s mean and 4.55 s max per move.
- Verified: replay quiz (ADR 0031) on Misty's 39 arena losing moves: `hybrid_all` avoids 26 and the baseline 20 to 21. On v6's 6 arena losses, `hybrid_all` avoids 3 and v6 itself 1.
- Verified: none of the parts was proven alone at 50 games (`fix_all_refill` 0.570, `hrr_rewind` 0.560, `hrr_extra_safe` 0.600, `hrr_history` 0.500, `hybrid_rerank_refill_rp` 0.500 over 100). The combination is what cleared the SPRT.
- Verified: `check_package.sh` passed on the v7 zip (sha256 starts 2b8ab64a).

## Alternatives considered

- Ship β 10 alone (v4/v5): superseded by the refill result.
- Rewind up to 10 particle snapshots: replay study shows little belief gain (true board kept 28.0% vs 26.2% of moves); left out of v7 to save time for the top-up.
- More particles or danger scouts on β 10: no game gain (ADRs 0033, 0035).

## Consequences

- The arena agent moves from `particle_ev100` (ADR 0019) to `hybrid_all_diag`. `scripts/package.sh` defaults to `misty` on this branch; pass `hybrid_all_diag` explicitly.
- `bot/` now depends on the Misty adaptation from PR 3; the v7 zip ships its license and credits files (`GPL-2.0.txt`, `credits.txt`).
- Open weaknesses (verified on arena replays): king moves made on one wrong guess (p_loss 0 from a single board), heavy pieces recaptured by known or remembered defenders (Tiger game 129vpdm5, d8e7 into Bg5), and hidden checks. The deeper search (ADR 0032) is the next candidate and is being tested against `hybrid_all`.

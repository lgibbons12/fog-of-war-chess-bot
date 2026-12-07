# 0032. Replace Misty's PCFR+ search in the hybrid with a two-core alpha-beta search over guessed boards

- **Status:** Proposed
- **Date:** 2026-12-07
- **Step:** Hybrid (experimental, after Step 4b)
- **Decided by:** Claude Code (approach approved by AJ in the project thread, Dec 7: speed-up, reply blend, cheap prune, time budget, both cores)
- **Source:** `docs/results/2026-12-07-deeper-search/`, `bot/deep_search.py`, `bot/deep_worker.py`

## Context

v6 (`hybrid_rerank_refill`) lost arena games to tactics: a queen took a guarded piece, and a 4-ply exchange went
unseen. Misty's search builds about 7k positions per second and stops at 240 expansions, so most candidate moves
are looked at one or two plies deep, and early in each search the opponent's replies are averaged (regret matching
starts uniform), so a capture of a defended piece looks like a material gain. The arena gives 2 cores and we
used 1, and we ended games with most of the clock unused.

## Decision

Behind a switch `deep=True` on `HybridMistyAgent` (agents `hybrid_deep`, `hybrid_deep_1core`), replace the call to
Misty's search (new hook `MistyAgent._run_search`; default unchanged) with `bot/deep_search.search`:

1. **Per board, full-information alpha-beta** (fail-soft negamax, transposition table, captures-first ordering)
   with capture-only quiescence (a side whose king is attacked searches all moves once), using python-chess
   pseudo-legal move generation on `FowBoard` (the referee's own rules). Material only; Misty's value scale
   (`tanh(cp/500)`, king capture +-1) so the rerank margins keep their meaning.
2. **Reply blend** at the first opponent ply: a reply that takes our king makes the board a loss; otherwise
   `0.7 x mean(their best 3 replies) + 0.3 x mean under the learned arena reply model (FeatureModel(V2_WEIGHTS))`,
   capped by their best capture (captures are always visible to the capturer). Not full worst case, to avoid
   paranoia about quiet replies the opponent cannot see.
3. **Static-exchange prune**: drop a candidate that loses >= 200 cp on its destination square on >= 75% of the
   boards, keeping at least 4 candidates.
4. **Iterative deepening to a deadline**: depth 1 and 2 for every candidate, then the best 6 / 4 / 3 at depth
   3 / 4 / 5+. Returns the last completed depth. Root score = mean over boards - 0.12 x king-loss share.
5. **Two processes**: a helper started once per game (`python -m bot.deep_worker`, private pipes, POSIX only)
   takes every other (candidate, board) pair of each depth. Any helper failure disables it for the game.
6. **Move budget** (`deep_budget`): 0.8 s for our first 4 moves, 1.5 s in the rest of the opening, 3 s middlegame,
   2 s endgame, x1.6 (cap 5 s) in tactical positions (visible capture available, king visibly attacked, the guard
   dropped moves, or we just lost a piece); paced by `0.9 x inc + (remaining - 20) / 30`; <= 0.2 s below 15 s.
   When `spend_clock` is also on (as in `hybrid_all`), the fix-5 budget is used instead.

## Alternatives considered

- **Speed up Misty's PCFR+ in place** (cache keys, skip `observation`): the regret passes over the whole tree each
  iteration are ~35% of the time and grow with the tree, so the gain is capped well below the alpha-beta gain.
- **Full worst case (minimax) on every reply**: rejected for paranoia (AJ); kept only for captures.
- **multiprocessing.Process / Pool**: harness pool workers are daemonic and cannot start children; a subprocess
  with pipes works in both the harness and the referee.
- **Split boards (not pairs) between processes**: unbalanced (e.g. 4 vs 3 boards) and the last partial depth
  wasted the helper's work; alternating pairs fixed that.

## Evidence

- **verified** ~7k -> ~78k positions/s on one core, ~100k on two; 1.79x at fixed depth with identical moves
  (33/33); mean completed depth 3.8 / 4.1 at a 2 s deadline; depth >= 4 on 64 of 69 moves in smoke games.
- **verified** Prune: 12% of candidates dropped, never the unpruned choice (65 positions); 1.6 ms per position.
- **verified** Time-safe: worst 2.01 s on 2.0 s deadlines; smoke games lowest clock 120 s; 500-move budget simulation stays above 10 s.
- **verified** 9 unit tests (`tests/test_deep_search.py`): king capture, refuses Qxd5 into a pawn guard, takes a free
  knight, escapes a rook attack, SEE values, deadline and board immutability, fallback, two-process equality, budget.
- **unverified** Playing strength: 2 smoke games (2-0) only. The combined bot gets the quiz and match.

## Consequences

Uses the second core and ~2-3x more clock per move than v6. Repetition draws are checked only for our root move;
the 50-move rule is ignored inside the search. Material-only evaluation (no king safety or mobility terms).
Strength vs `hybrid_rerank_refill` is open; if the combined bot wins, `deep=True` goes into the arena candidate.
ADR number may collide with other Dec 7 branches; renumber on merge.

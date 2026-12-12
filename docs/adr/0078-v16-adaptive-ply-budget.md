# 0078. Screen legal V16 moves at two plies and share a 1,000-ply cap

- **Status:** Proposed
- **Date:** 2026-12-09
- **Step:** V16 experiment
- **Decided by:** Claude Code

## Decision

When the tree reranker runs, start with a two-ply screen of every legal root
that is compatible with the search worlds. Predict the screen reply from the
opponent's private observations using capture, promotion, and centrality
ordering. A shared private history gets one reply.

After a complete screen, promote the baseline and up to three challengers to
three plies, then rank the survivors for a four-ply pass. The deeper policy
scores up to four replies on the six highest-weight boards of the opponent's
posterior. Screen up to ten of our continuations per observation group. Use scores
from a deeper pass only when the baseline and the highest-ranked challenger
both have usable scores there. Keep the existing final margin and safety
checks.

Share one cap of 1,000 simulated move applications across all depths and
boards, including hypothetical replies evaluated on the opponent's posterior.
The cap covers decision-tree and opponent-policy moves. Historical belief
reconstruction and internal static exchange computations remain under
wall-clock limits. The all-root pass has up to 650 ms and the deeper passes
share up to one further second. Either cap or an unavailable prediction can
leave a pass incomplete.

## Evidence

**Verified:** targeted tests cover charging multiple worlds, enforcing a shared cap
on opponent-policy work, and promoting a lower-ranked candidate. **Unverified:**
full-game completion rates and playing strength.

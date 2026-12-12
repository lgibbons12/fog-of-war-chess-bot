# ADR 0027: Phase-aware Misty clock

Status: accepted (opt-in candidate)

The `misty_clock` agent keeps Misty's belief/search core, but allocates a bounded per-move slice from remaining time, increment, game phase, tactical urgency, and belief uncertainty. Opening moves are capped to preserve credit; middlegame moves receive the largest quiet-position share; tactical moves can borrow against the reserve; endgames are intentionally cheaper unless belief recovery is possible.

This remains opt-in because the controlled arena is small. In the recorded tests it scored 87.5% (14-0-2) versus `hunter`, 81.25% (6-1-1) versus `particle_ev100`, and 29.2% (3-1-8) versus `misty_fixed` (95% intervals are wide). The fixed matchup exposes the main risk: when the belief set is depleted, the fallback is nearly free and search depth collapses. The recovery branch now spends time attempting to rebuild belief rather than permanently accepting that fallback.

The candidate is packaged and tested, but should not replace the fixed control until a larger paired arena confirms recovery behavior and clock survival under longer games.

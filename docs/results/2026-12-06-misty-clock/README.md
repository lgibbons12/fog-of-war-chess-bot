# Misty phase-clock and situation tests

The clock candidate is `misty_clock`; `misty_clock_arena` is the slower arena variant. Both use Misty's core belief/search code and differ only in time policy. The policy is phase-aware (opening, middlegame, endgame), gives tactical positions priority, and preserves a reserve for belief recovery.

## Results

| matchup | games | W-D-L | score | interpretation |
|---|---:|---:|---:|---|
| `misty_clock` vs `hunter` | 16 | 14-0-2 | 87.5% | strong tactical/king-safety edge; short, decisive games |
| `misty_clock` vs `particle_ev100` | 8 | 6-1-1 | 81.25% | good against a broad-sampling opponent; black-side result was perfect in this sample |
| `misty_clock` vs `misty_fixed` | 12 | 3-1-8 | 29.2% | fixed control spends more consistently in depleted late positions |

These are directional tests, not a rating claim: samples are small and seeds are fixed. The raw logs and telemetry are in this directory. The clock report shows opening mean budget 181 ms with depth about 5, middlegame 161 ms with deeper searches on tactical turns, and endgame 54 ms where 53/72 moves were already belief-depleted in the pre-recovery run.

## Why the results differ

The clock policy wins where tactical prioritization matters and the opponent exposes king captures. It loses to fixed Misty because the fixed control keeps paying roughly 200 ms even after the belief set has become difficult; the clock candidate protects its reserve and then falls back quickly. That is a real tradeoff, not a timing bug. The recovery branch changes this behavior for future runs, but needs a larger paired arena before promotion.

The short-clock referee test completed normally (109 plies, no timeout, king-capturable termination), and the full Python test suite passes.
